> Archived before the SIMD filtering and heap changes. [Current results](../REPORT.md) · [Frozen search source](flat.blood.txt)

# CPU flat search on Apple M5

[Search and memory tables](results/tables.md) · [Phase times](results/phases.md) · [Raw samples](results/samples.csv) · [Reproduce](../README.md#reproduce-the-comparison)

## Results

**FAISS kernel selection changed the winner.** On the 24 upstream L2 shapes, Blood BLAS won all 12 comparisons at nq 100 and lost all 12 at nq 10,000. Relative to FAISS with upstream settings, the median of the 12 individual speed ratios was **1.82×** for the smaller batch and **0.69×** for the larger one. Each shape counts equally. When both engines used their BLAS branches, **FAISS won all 12 smaller cases too**. The early advantage came from choosing BLAS below the upstream threshold.

|Matched L2 batch, nb 10,000 and k 10|FAISS ms|Blood BLAS ms|FAISS queries/s|Blood queries/s|Speed|
|---|---:|---:|---:|---:|---:|
|D 64, nq 100|3.493|1.199|28,629|83,435|2.91×|
|D 64, nq 10,000|78.237|112.778|127,816|88,670|0.69×|
|D 128, nq 100|6.640|1.354|15,059|73,877|4.91×|
|D 128, nq 10,000|85.641|120.314|116,767|83,116|0.71×|

The unchanged stock script reported mean times of 3.401 ms and 80.11 ms for the two D 64 rows. These are separate from the interleaved medians above.

### Dispatch control

The [control](results/dispatch/tables.md) repeated the 12 smaller shapes with `distance_compute_blas_threshold = 0` in the FAISS worker. It kept the reservoir switch at 5 and used the [same input bytes](results/dispatch/inputs.csv), two warm-ups per worker and eight rotating rounds. It passed the [independent checks](results/dispatch/checks.csv) with **zero ID differences**. Median Blood speed relative to this FAISS configuration was **0.69×**, ranging from 0.64× to 0.91×. For D 128 and k 10 the control measured FAISS at 0.952 ms and Blood at 1.350 ms, reversing the primary 4.91× result. Thus the small-batch result supports trying a lower dispatch threshold on this machine. Other CPUs and BLAS libraries need their own measurements.

The chart below uses the original FAISS settings. The [control samples](results/dispatch/samples.csv) and [control audit](results/dispatch/audit.txt) are separate. The primary and control runs used the same Blood search source. The control added a driver mode and a worker threshold setting after primary timing. [Primary hashes](results/primary-linkage.txt) and [final hashes](results/linkage.txt) record the change.

![Search speedup by method, batch, dimension and k](results/speed.svg)

### Direct search and extensions

The SIMD loop beat the scalar reference in 16 of 20 comparisons. The median scalar-to-SIMD ratio was 1.68×. Direct SIMD trailed FAISS in all 20. At D 64, nq 100 and k 10, scalar took 10.843 ms and SIMD took 5.742 ms. For one query over 1,024 rows of D 17, scalar was fastest at 2.88 µs L2 and 2.55 µs IP. Wrapper overhead matters at this scale.

Blood BLAS won five of eight extra comparisons. With D 63, nq 32 and k 7, it achieved 4.48× on L2 and 6.49× on IP. At D 64, nq 2,048 and k 10, the ratios fell to 0.86× and 1.09× respectively. The largest database also exposed add cost. For 65,536 × 128 L2, Blood BLAS took 4.40 ms to add versus 2.71 ms for FAISS. Its 2.22 ms search versus 3.91 ms for FAISS barely offset this difference for a single batch.

### Memory and variance

At D 128, nq 10,000 and k 100, Blood BLAS reached 29.91 MiB peak RSS versus 97.76 MiB for FAISS through Python. The reduction was 69.41% for process peak and 66.45% for extra RSS after inputs loaded. The smaller score tile limits scratch memory. At D 64, nq 100 and k 10, extra memory instead **increased 24.42%** to 3.34 MiB from 2.69 MiB. On 65,536 × 128 L2, measured add growth was 512.75 versus 513.00 bytes per vector. Both store the same 512 bytes of float32 data.

![High-water RSS before and after index creation and search](results/memory.svg)

The median CV over 104 method and case pairs was 1.64%. The noisiest row, direct on wide L2, reached 37.62%. Interpret close results with care. Median aggregate process CPU time divided by wall time across warm-up and measurement was about 0.999 for each engine. The largest observed ratio was 1.002, consistent with one active core. All 832 timed samples matched their own exported preflight ID and score checksums at the sampled positions. See the [audit](results/audit.txt), [tests](results/tests.txt) and [linkage](results/linkage.txt).

## Accuracy

The [preflight](results/checks.csv) covers all timed shapes and six additional tie and padding cases. It uses two incremental additions for each engine. Each run verifies shapes, sorted scores, distinct valid IDs, exact missing-neighbor sentinels and every score against its own returned ID. The oracle forms a full query tile against the database in float64, then uses partial selection and sorting, independent of the Blood heap and FAISS. L2 uses the norm identity in float64. The separate Blood scalar path sums squared differences in float32. The adapter calls the actual FAISS CPU index for every FAISS result.

|Seeded inputs only|Queries across k¹|Valid ranks inspected|ID positions differing from FAISS|Neighbor sets differing from FAISS|Sets below oracle optimum²|Max score error vs oracle|
|---|---:|---:|---:|---:|---:|---:|
|FAISS|125,378|4,525,988|0|0|2|6.91e−5|
|Blood BLAS|125,378|4,525,988|105|3|3|6.75e−5|
|Blood direct|5,378|85,988|0|0|0|1.17e−5|
|Blood scalar|5,378|85,988|2|0|0|5.80e−5|

¹ Counts one query for each requested k. Direct and scalar omit the 10,000-query sweep.  
² At least one sorted, recomputed true score differed from the optimal sorted scores by more than 1e−12. This stricter diagnostic is separate from the tolerance gate.

All returned scores passed an absolute tolerance of 1e−6 × D plus 3e−6 × |true score|. Sorted true scores of selected IDs must fall within twice this tolerance of the optimal scores. The FAISS-to-Blood rank score limit is four times the tolerance. The extra margin allows both float32 paths to round and to select different IDs at the boundary. These thresholds apply to the bounded synthetic data.

The three BLAS set differences were for L2, nq 10,000 and k 100. One occurred at D 16 and two at D 64. The worst true score displacement was 8.434e−6. FAISS also missed the strict optimum twice at D 16, with displacement below 9.75e−7. In the separate crafted IP test, all three Blood paths differed from FAISS on one of three sets at k 2. The true scores were identical. Blood breaks equal scores by ascending ID. The [unit tests](../verify.blood) also check empty inputs, copied storage, a one-ULP IP difference, padding, odd tails and both tile boundaries.

## Workloads and timing

- The [upstream script](https://github.com/facebookresearch/faiss/blob/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f/benchs/bench_index_flat.py) uses IndexFlatL2, nb 10,000, D 16/32/64/128, nq 100/10,000 and k 1/10/100. It sets one OpenMP thread and the reservoir switch to 5. The effective loop count is 10. It discards two warm-ups and prints the mean and population standard deviation of eight calls, in **ms** for nq 100 and **seconds** for nq 10,000. [Stock stdout](results/stock.txt) comes from the unchanged script. Its [stderr](results/stock.stderr) records the Linux /proc/cpuinfo probe. Hardware identification uses sysctl separately.
- The [matched grid](results/cases.csv) retains all 24 search shapes, float32, upstream SyntheticDataset with seed 1338 and the same FAISS settings. Data generation is outside measurement. Files are saved once per shape and reused across k and methods. The dataset depends on nq. [Input hashes](results/inputs.csv) identify all 36 files. Extra L2 and IP cases span 1,024 to 65,536 rows, dimensions 17, 63, 64 and 128, batches of 1, 8, 32 and 2,048, and k of 7 or 10.
- FAISS selects its own kernel. The [dispatch rule](https://github.com/facebookresearch/faiss/blob/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f/faiss/utils/distances.cpp#L651-L664) for these single-thread searches uses nq × D ≥ 128,000 for the BLAS branch, with possible specializations such as fused top-1. This includes all nq 10,000 cases and both 2,048-query cases. Other cases use the sequential branch. Blood paths are selected explicitly. Timing scalar and direct for nq 10,000 would repeat up to 12.8 billion component operations per call, so the large grid only compares FAISS with Blood BLAS. Direct and BLAS are both measured on the 2,048-query extension.
- Each matched round runs one fresh process per method and case, serially. The first method rotates each round. Each process loads the saved arrays, creates the index and adds the database in one call. There are two warm-ups per process. Timing covers output allocation and search, including the Python wrapper on FAISS. Imports, file reads, conversion, index creation, add, checksum reads and output release occur outside query timing. Results are consumed at a rotating rank after each call, including warm-ups. Microcases average 200 calls for nq 1 and three for nq 32 to limit timer noise. All others measure one call. Eight rounds yield eight samples per row. The stock script instead calls get_queries inside its timer and discards results.
- Reported latency is the median per batch in microseconds. Queries/s = nq × 1e6 / latency. Speedup = median FAISS latency / median Blood latency. CV = population standard deviation / mean of eight samples. There is no outlier removal. [Phase times](results/phases.md) include two warm-ups together. Reshape and contiguity checks on FAISS use views. Blood reads floats directly. A zero creation time can reflect a folded constructor or timer resolution.
- The [environment record](results/environment.txt) lists compiler and wheel details. Both Blood binaries use `--release --opt 3`, with no fast-math override. FAISS comes from faiss-cpu 1.16.1. The wheel reports OPTIMIZE DD ARM_NEON MAC_METAL. Its exact C++ build command is unavailable. Both BLAS paths link Accelerate. Metal support is present in the wheel, but the test only constructs CPU indexes. BLOOD_THREADS, OMP_NUM_THREADS, OPENBLAS_NUM_THREADS and VECLIB_MAXIMUM_THREADS are all 1. The FAISS process also sets and checks its OpenMP limit.
- The [run log](results/run.log) records delays for busy periods. Before each group, total CPU must be below 340% on this ten-core Mac. The maximum for any process other than macOS mediaanalysisd must be below 95%. Total load counts that service. These snapshots reduce overlap with active jobs. They cannot rule out background activity during a group. No CPU affinity, fixed clock or exclusive host was available.

## Memory accounting

The [samples](results/samples.csv) record Darwin ru_maxrss in bytes at process initialization, after reading both files, after add and after search. Peak is the final high-water mark, extra is peak minus loaded high-water, and measured bytes per vector is (after add − loaded) / nb. Use the median of each within-process difference. Savings = 100 × (1 − Blood / FAISS) for the corresponding medians. A negative value means higher Blood usage. Fractions based on small deltas are noisy. A zero delta can indicate reuse under a previous peak. These are resident high-water readings, not isolated allocation counts.

Both indexes require **4 × D logical bytes per stored vector**, or 0% reduction in the raw vector payload. Process peaks include the input arrays, index copy, outputs, search scratch and runtime. Python, NumPy, wrapper and native library overhead inflate the FAISS starting point. Incremental measurements still include allocator effects and lazy library initialization. The matched comparison does not measure a standalone C++ process or establish a universal memory advantage.
