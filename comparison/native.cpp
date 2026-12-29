// Optional standalone C++ client of the same FAISS dylib as the Python wheel.
#include <faiss/IndexFlat.h>
#include <faiss/utils/distances.h>
#include <chrono>
#include <cstdlib>
#include <dlfcn.h>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <sys/resource.h>
#include <vector>


using namespace std::chrono;
using faiss::idx_t;
using std::string;
using std::vector;

static auto now_ns() {
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
static rusage usage() {
    rusage u{};
    if (getrusage(RUSAGE_SELF, &u)) throw std::runtime_error("getrusage");
    return u;
}
static int64_t cpu_ns() {
    auto u = usage();
    return ((u.ru_utime.tv_sec + u.ru_stime.tv_sec) * 1000000LL
            + u.ru_utime.tv_usec + u.ru_stime.tv_usec) * 1000;
}
static vector<float> load(const string& path, size_t n) {
    vector<float> x(n);
    std::ifstream input(path, std::ios::binary);
    if (!input.read(reinterpret_cast<char*>(x.data()), n * sizeof(float)) ||
            input.peek() != EOF) throw std::runtime_error("wrong size: " + path);
    return x;
}
template<class T> static void save(const string& path, const vector<T>& x) {
    std::ofstream out(path, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.write(reinterpret_cast<const char*>(x.data()), x.size()*sizeof(T));
    out.close();
}

int main(int argc, char** argv) try {
    static_assert(sizeof(idx_t)==8 && sizeof(float)==4);
    if (argc!=9) throw std::runtime_error("method name metric nb d nq k calls");
    const string method=argv[1], prefix=string("build/")+argv[2], metric=argv[3];
    const auto nb=std::stoll(argv[4]), d=std::stoll(argv[5]), nq=std::stoll(argv[6]);
    const auto k=std::stoll(argv[7]), calls=std::stoll(argv[8]);
    if ((method!="cpp" && method!="default") || (metric!="ip" && metric!="l2") ||
        nb<=0 || nq<=0 || k<=0 || d<=0 || calls<0) throw std::runtime_error("invalid case");
    // Resolve the runtime already loaded by FAISS. The wheel relocates libomp.
    auto omp_get_max_threads=reinterpret_cast<int(*)()>(dlsym(RTLD_DEFAULT,"omp_get_max_threads"));
    if (!omp_get_max_threads) throw std::runtime_error("missing OpenMP runtime");
    if (omp_get_max_threads()!=1 || faiss::distance_compute_min_k_reservoir!=100)
        throw std::runtime_error("unexpected FAISS defaults");
    faiss::distance_compute_blas_threshold=0;
    if (method=="cpp") faiss::distance_compute_min_k_reservoir=5;
    const auto init=usage().ru_maxrss;
    const auto t0=now_ns();
    auto x=load(prefix+".x", nb*d), q=load(prefix+".q", nq*d);
    const auto loaded=now_ns();
    const auto base=usage().ru_maxrss;
    const auto t1=now_ns();
    std::unique_ptr<faiss::IndexFlat> index;
    if (metric=="ip") index=std::make_unique<faiss::IndexFlatIP>(d);
    else index=std::make_unique<faiss::IndexFlatL2>(d);
    const auto created=now_ns();
    index->add(nb,x.data());
    const auto added=now_ns();
    const auto stored=usage().ru_maxrss;
    vector<float> scores(nq*k);
    vector<idx_t> ids(nq*k);
    if (!calls) {
        index->search(nq,q.data(),k,scores.data(),ids.data());
        const string output=prefix+"-"+argv[7]+"-"+method;
        save(output+".dist",scores);
        save(output+".ids",ids);
        std::cout<<"threads="<<omp_get_max_threads()<<" blas_threshold="
            <<faiss::distance_compute_blas_threshold<<" reservoir="
            <<faiss::distance_compute_min_k_reservoir<<" query_tile="
            <<faiss::distance_compute_blas_query_bs<<" database_tile="
            <<faiss::distance_compute_blas_database_bs<<"\n";
        return 0;
    }
    int64_t warm=0, timed=0, checksum=0;
    double value=0;
    const auto cpu=cpu_ns(), wall=now_ns();
    for (int64_t i=0; i<calls+2; ++i) {
        const auto a=now_ns();
        index->search(nq,q.data(),k,scores.data(),ids.data());
        const auto dt=now_ns()-a;
        (i<2 ? warm : timed)+=dt;
        const auto j=(i*7919)%ids.size();
        checksum+=ids[j];
        value+=scores[j];
    }
    const auto elapsed=now_ns()-wall, used=cpu_ns()-cpu;
    const auto high=usage().ru_maxrss;
    std::ofstream out("build/stats");
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out<<std::setprecision(17)<<loaded-t0<<",0,"<<created-t1<<','<<added-created
       <<','<<warm<<','<<timed<<','<<init<<','<<base<<','<<stored<<','<<high
       <<','<<checksum<<','<<value<<','<<used<<','<<elapsed;
    out.close();
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
