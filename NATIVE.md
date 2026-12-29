# Native C++ FAISS versus Blood

[Matched timings](results/native/tables.md) · [Throughput and memory](results/native/details.md) · [Raw samples](results/native/samples.csv) · [Load and retries](results/native/load.csv) · [Checks](results/native/checks.csv)

**Yes, Blood beat native C++ FAISS on this M5.** With BLAS enabled in both engines, Blood won all 24 upstream squared-L2 shapes by median latency. It won 168 of 192 paired rounds. The median speedup across the 24 shapes was **1.78×**. This replaces the earlier 2.14× Python-based headline for native comparisons. The earlier run also had different load conditions, so subtracting those two speedups would misstate the Python cost.

|Batch size|Blood speed versus C++|Range across shapes|Paired wins|Python latency relative to C++|
|---|---:|---:|---:|---:|
|100 queries|1.57×|1.09–1.80×|72/96|1.043×|
|10,000 queries|1.93×|1.60–2.26×|96/96|1.0001×|
|Both batches|1.78×|1.09–2.26×|168/192|1.008×|

Each row gives medians across shape ratios. Each shape uses 10,000 indexed vectors, dimension 16, 32, 64 or 128, and k 1, 10 or 100. All ratios in this table use the upstream benchmark’s top-k setting. The same-run Python comparison gives a 1.78× median Blood speedup as well. Removing Python leaves the main result intact.

![Blood speed relative to native C++ FAISS at the benchmark setting](results/native/relative.svg)

### What changed without Python

For **10,000 queries, D 64, k 10**, Blood took **42.04 ms**, native FAISS took **75.00 ms** and Python FAISS took **74.45 ms**. A small negative Python-minus-C++ difference is consistent with measurement noise. Across the 12 large-batch cases, Python-to-native latency ratios ranged from 0.982× to 1.015×. Median coefficient of variation across the two native engines was 1.52%.

FAISS’s top-k setting mattered more on this case. With the library’s normal switch of 100 instead of the benchmark’s 5, C++ took **56.11 ms**, reducing the Blood advantage from 1.78× to **1.33×**. With that default, Blood still won all 24 median comparisons and 172/192 rounds. Only the k 10 cases on the upstream grid change selection algorithm.

For **100 queries, D 64, k 10**, Blood took 419 µs, C++ took 754 µs and Python took 812 µs. Short batches were less stable. The median coefficient of variation across Blood and C++ at nq 100 was 37.35%. Two warm-ups do little to stabilize very short operations. The results support a stronger conclusion about sustained large batches than individual short requests.

### Repeating short searches for longer

The [second run](results/native/long/tables.md) repeats all 18 cases with at most 100 queries. It keeps eight paired rounds and two warm-ups. Each 100-query worker now times 96 searches at k 1 and 10, or 32 at k 100. The 1, 8 and 32-query workers time 20,000, 40 and 256 calls respectively. See the [call counts](results/native/long/cases.csv), [variation](results/native/long/details.md), [raw samples](results/native/long/samples.csv) and [load log](results/native/long/load.csv). The driver accepted 144 groups, retried 16 and retained 512 measurements. All 64 preflight comparisons passed.

On the 12 upstream 100-query cases, Blood won **96/96** rounds against benchmark C++ and **95/96** against default-selection C++. Median speedups were **2.08×** and **1.99×** respectively. The median coefficient of variation across Blood and benchmark C++ fell to 11.38%. The median Python-to-C++ latency ratio was 0.988×. The small Python difference changed sign with repetition. The Blood advantage held in both runs. The headline uses the full primary run only.

### Where FAISS won

The eight extension cases add inner product, odd dimensions, a single query and a wider database. Blood won six at the benchmark setting. Native FAISS won two squared-L2 cases. For a single query over 1,024 rows at D 17, it took 5.05 µs versus 7.77 µs in Blood. For eight queries over 65,536 rows at D 128, it took 1.58 ms versus 1.64 ms. The latter gap was small relative to variability. With the default top-k setting, FAISS retained only the single-query L2 lead.

Both L2 losses persisted in the longer run. The **single-query** case shows where Python can matter. C++ took 5.09 µs, Python took 6.38 µs and Blood took 6.82 µs. C++ won all eight rounds against Blood. For eight queries, C++ took 1.538 ms and Blood took 1.589 ms. C++ won five of eight rounds. With default selection, native FAISS won both cases in this run.

### Where the time goes

Separate one-second macOS samples of the [standalone C++ client](results/native/profile-cpp.txt) and [Blood](results/native/profile-blas.txt) show execution in Accelerate libBLAS in both processes. On the 10,000-query D 64 k 10 L2 case, 534 of 787 C++ main-thread samples passed through FAISS’s reservoir result handler. This is the top-k selection step. The [Blood implementation](flat.blood) filters groups of scores with SIMD before updating its heap. Selection cost helps explain why changing FAISS’s reservoir switch reduced the gap. Sampling cannot attribute the entire difference to one optimization.

### Accuracy and controls

All 112 primary method and case combinations passed the independent float64 [preflight](results/native/checks.csv). Across the 32 cases, C++ and Python FAISS produced byte-identical scores and IDs at switch 5. Blood differed from C++ on three near-tied neighbor sets, with maximum sorted true score displacement under 8.44e−6. All original tolerances apply. Every worker consumes sampled IDs and scores. The post-run audit checks those values against the worker’s preflight export.

The driver accepted 256 complete groups and retried 72, retaining 896 timing rows. Median host idle before accepted groups was about 94%. During accepted groups the median estimated activity outside the benchmark was about 5.6% of total machine capacity. These are CPU measurements, not a claim that background processes stopped.

## What is timed

The [C++ executable](comparison/native.cpp) links directly to the libfaiss.dylib distributed with faiss-cpu 1.16.1. It uses C++ headers from [the pinned upstream tag](https://github.com/facebookresearch/faiss/tree/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f). The executable runs without an interpreter and calls the native `faiss::IndexFlatL2` or `faiss::IndexFlatIP` search method. The wheel supplies compiled FAISS and its OpenMP runtime. Using the same library in the Python and C++ processes holds the native implementation constant. The [binary record](results/native/environment.txt) includes the loaded library paths, compiler, flags and hashes.

All methods search the same saved float32 files. The [Blood driver](bench/idle.blood) checks and consumes results outside the query timer. It starts fresh workers, rotates their order and collects eight accepted paired rounds. Every worker uses two warm-up calls. NQ 1 uses 2,000 measured calls per round, NQ 32 and 100 use five, and other cases use one. Latency is per whole batch. A paired win compares calls averaged within the same round. Shape speedup divides median native C++ time by median Blood time. The aggregate is the median of shape speedups. No latency outliers are removed.

|Label|Search and output handling|
|---|---|
|cpp|C++ FAISS, preallocated and reused output arrays, upstream benchmark reservoir switch 5|
|default|Same C++ client with FAISS's normal reservoir switch 100, still forcing BLAS|
|faiss|Python FAISS search, including wrapper checks and fresh NumPy outputs, switch 5|
|blas|Blood BLAS search with fresh float32 and int64 outputs on every call|

The two C++ settings differ only for 5 ≤ k < 100 on this grid. At k 1 and 100 the comparison reuses the identical C++ path. For all FAISS workers, `distance_compute_blas_threshold=0`, the query tile is 4,096 and the database tile is 1,024. The single-thread [dispatch logic](https://github.com/facebookresearch/faiss/blob/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f/faiss/utils/distances.cpp#L651-L702) routes these searches to the BLAS branch. The alternate ARM NEON fused top-1 kernel only handles dimensions 1 through 8 in this revision. Workload dimensions start at 16. Both products use Apple Accelerate. OpenMP, Accelerate, Blood and OpenBLAS thread limits are set to one. The C++ client also verifies the OpenMP limit at runtime.

The Python and C++ workers use separate processes. Their time difference includes wrapper overhead, output allocation and system noise. It cannot isolate the exact interpreter cost. Startup, imports, input loading, index construction, add, warm-up, result consumption and output destruction are outside measured query time. The native C++ worker also allocates output buffers before warm-up. This setup favors native FAISS on allocation.

The [first build hashes](results/native/first-build.sha) identify the primary runner. Adding the longer run changed the Blood benchmark driver. Both runs used the same Blood search source, compiler flags, load checks and native C++ executable. The final driver supports both modes.

## Idle conditions

The measurement host has ten CPU cores. Before each group the driver requires at least 90% aggregate idle CPU over a half-second sample. It reads per-core Mach CPU ticks. During each group it subtracts the child processes' aggregate CPU time from system CPU use. It retries the whole group if other activity averages over one core, if a timed worker's process CPU to wall time ratio is outside 0.95–1.05, or if tick counts fall outside the expected sampling range. The post-check covers the whole group including worker launches. Short bursts may still occur. This is a shared machine without CPU affinity or a fixed frequency.

The [load log](results/native/load.csv) includes failed attempts. The `waits` column counts idle checks that failed before an attempt. The final table uses only accepted groups. An initial pilot used macOS host_statistics, which sometimes returned stale counters across a short interval. The full run restarted with host_processor_info. No pilot sample enters these results.

## Reproduce

Use the [same compiler, checkout, Python 3.12 environment and inputs](README.md#reproduce-the-comparison). Run from this directory. The idle monitor is specific to this ten-core Mac. Run only one comparison at a time because workers share build/stats.

```sh
make check
make native
make native-long
make native-report
```

The first command recreates original inputs and hashes. Skip it if the primary inputs and results/inputs.csv are already present. The native target verifies those files, validates full results against the float64 oracle, then waits for idle windows and benchmarks. `make native-check` runs only the validation part. `make native-report` regenerates the tables and SVG from CSV, then [independently checks](results/native/audit.txt) the input hashes, order, acceptance criteria, sampled output checksums and timings. The audit also requires the preflight exports in build/. See [implementation decisions](DECISIONS.md) and [license notices](NOTICE.md).

For the optional profiles, run these commands separately from the benchmark. The extra calls keep each process active during sampling. No profiled timing enters either report.

```sh
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 BLOOD_THREADS=1
./build/native cpp stock-64-10000 l2 10000 64 10000 10 36 &
pid=$!
sleep 0.25
sample "$pid" 1 1 -file build/native-cpp.txt
wait "$pid"
./build/lab worker blas stock-64-10000 l2 10000 64 10000 10 56 &
pid=$!
sleep 0.25
sample "$pid" 1 1 -file build/native-blas.txt
wait "$pid"
sh study/excerpt.sh build/native-cpp.txt
sh study/excerpt.sh build/native-blas.txt
```
