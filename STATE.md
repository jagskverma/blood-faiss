# Project state · 29 Dec 2026

[Native comparison](NATIVE.md) complete on Apple M5. The standalone C++ client and Python use the same FAISS 1.16.1 library. Both engines use single-threaded Accelerate. The Blood CLI and search code remain independent of FAISS and Python.

Blood won all 24 upstream L2 cases by median latency, 1.78× median speedup over C++ and 168/192 paired wins. Longer repetitions for 100-query cases gave 2.08× and 96/96 wins. Native FAISS led on single-query and wide eight-query L2. The earlier 2.14× result in REPORT.md used Python under different load conditions.

Verified five Blood test groups and the demo. Both audits passed. The native runs retained 896 and 512 timing samples after 88 group retries. Python and C++ FAISS matched byte for byte. Blood had three near-tied neighbor set differences within tolerance. See results/native/ for data, profiles and linkage.

No open blocker. Further work could target single-query L2. Keep the longer short-batch control when testing changes. Run the native targets in NATIVE.md sequentially on an idle machine.
