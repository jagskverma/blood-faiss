#!/bin/sh
# Screen only. Use the full interleaved harness for final measurements.
set -eu
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 BLOOD_THREADS=1
name=build/tune
cp build/stock-64-10000.x "$name.x"
head -c 262144 build/stock-64-10000.q > "$name.q"
for k in 1 10 100; do
    for exe in "$@"; do
        "./build/$exe" worker blas tune l2 10000 64 1024 "$k" 0
        for ext in dist ids; do
            f=$name-$k-blas.$ext
            if [ "$exe" = before ]; then cp "$f" "$f.ref"; else cmp "$f" "$f.ref"; fi
        done
    done
done
echo "variant,k,round,read_ns,convert_ns,create_ns,add_ns,warm2_ns,query_ns,init_rss,loaded_rss,added_rss,peak_rss,checksum,value,cpu_ns,wall_ns"
for r in 1 2 3; do
    for k in 1 10 100; do
        ./build/lab quiet
        for exe in "$@"; do
            "./build/$exe" worker blas tune l2 10000 64 1024 "$k" 3
            echo "$exe,$k,$r,$(cat build/stats)"
        done
    done
    first=$1
    shift
    set -- "$@" "$first"
done
