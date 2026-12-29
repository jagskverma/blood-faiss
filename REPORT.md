# Blood vs Python FAISS with BLAS enabled

The [newer native comparison](NATIVE.md) measures the same FAISS library directly from C++ under tighter CPU load controls. It found a 1.78× median speedup on the 24 upstream cases. All measurements below use the earlier Python client.

**Blood won all 24 upstream L2 shapes on the Apple M5.** It won 191 of the 192 paired rounds. The median speedup across shapes was **2.14×**, up from **0.69×** for the [original Blood implementation](baseline/REPORT.md). Eight additional L2 and IP cases brought the total to **30 wins in 32 shapes**. Two small-batch L2 cases favored FAISS slightly.

[All BLAS results](results/blas.md) · [BLAS control samples](results/dispatch/samples.csv) · [Automatic dispatch samples](results/samples.csv) · [Reproduce](README.md#reproduce-the-comparison)

|Squared L2, 10,000 indexed vectors|Previous median|New median|New range|Shape wins|Paired round wins|
|---|---:|---:|---:|---:|---:|
|100 queries, FAISS threshold set to zero|0.69×|2.12×|1.59–2.54×|12/12|95/96|
|10,000 queries, automatic FAISS BLAS branch|0.69×|2.18×|1.30–2.96×|12/12|96/96|

The comparison uses CPU FAISS 1.16.1 with one OpenMP thread and the upstream benchmark's reservoir switch of 5. Both engines call Accelerate. Each ratio divides the median FAISS latency by the median Blood latency for the same inputs. Each shape has equal weight. Ratios above 1 favor Blood. The chart compares each version to its own paired FAISS run.

![Before and after relative speed for all 24 squared L2 cases](results/blas.svg)

## How to interpret the win

Both implementations did an exhaustive float32 search. Blood used the BLAS path throughout. FAISS automatically selects its BLAS branch for the 10,000-query and 2,048-query cases. For every other case, the [threshold-zero control](results/dispatch/tables.md) reran both engines with the same saved inputs. This includes six additional controls for the smaller L2 and IP workloads. Top-1 can use specialized FAISS logic. The [automatic dispatch table](results/tables.md) and [full path chart](results/speed.svg) include FAISS direct-loop timings and should be read separately.

|D 64, k 10, 10,000 indexed rows|FAISS ms|Blood ms|FAISS queries/s|Blood queries/s|Speedup|
|---|---:|---:|---:|---:|---:|
|100 queries|0.865|0.477|115,663|209,497|1.81×|
|10,000 queries|119.422|53.868|83,737|185,640|2.22×|

**Uncertainty is substantial.** Among the 48 engine and shape combinations on the upstream grid, median coefficient of variation was 23.06%, with a maximum of 40.48%. The paired results favor Blood consistently even when clock rates or background load vary. For example, FAISS alone took 93.08 ms at D 64, k 10 and nq 10,000 in the separate unmodified stock run, compared with 119.42 ms during the interleaved run. The scope is this machine, wheel, benchmark configuration and Python API. A native C++ caller, other BLAS libraries, other thread counts or other FAISS tuning can change the result.

## Where the time went

A [paired profile](study/paired.csv) ran the old and new Blood sources on identical data with alternating order. Four rounds each included two warm-up calls and two measured calls. Each cell below is the median of eight measured stage durations, in ms. The input was 10,000 queries over 10,000 rows with D 64.

|k|Original SGEMM|New SGEMM|Original scan and heap|New scan and heap|Scan share before → after|
|---:|---:|---:|---:|---:|---:|
|1|30.76|15.01|78.27|14.50|73% → 49%|
|10|34.76|16.33|104.51|28.29|75% → 63%|
|100|28.88|15.92|241.87|106.51|89% → 87%|

The biggest cost was scanning scores and keeping the best k. At k 100 this remains the largest cost. Each share is the median per-call fraction of measured setup, GEMM and scan time. Stage timers exclude result allocation and final heap sorting. They ran separately from the uninstrumented release measurements. On the FAISS side, [stack samples](study/README.md) placed 955 of 1,477 main-thread samples inside the reservoir result handler at k 10 and 1,179 of 1,565 at k 100.

### Changes retained in Blood

1. Ask SGEMM for unscaled dot products. Apply the IP sign or L2 factor of two in the score loop.
2. Compare eight scores against the cutoff with SIMD. Visit only matching lanes in ascending ID order. Recheck the cutoff after each heap update. Since the cutoff never increases, skipped scores cannot displace an earlier result.
3. For eligible L2 searches, pack the exact nonnegative float32 bits and the 32-bit ID into one 64-bit key. Build the heap bottom-up, then compare and move one key per entry. The general heap handles IP, k 1, padding, k above 1,024 and IDs wider than 32 bits. Precision is unchanged.
4. Switch the tile from 256 × 1,024 to 128 × 2,048. Both have a 1 MiB maximum. The [screening trials](study/README.md) found little reason to use larger scratch buffers.

## Extensions and regressions

With both BLAS paths selected, Blood won all four IP cases and two of four extra L2 cases. For 2,048 queries over 4,096 rows at D 64, k 10, speedups were 1.62× L2 and 1.74× IP. For the smaller IP case with a single query, wrapper overhead can dominate the few microseconds measured.

|L2 extension where FAISS led|FAISS median|Blood median|Speed ratio|Blood round wins|
|---|---:|---:|---:|---:|
|1 query, 1,024 rows, D 17, k 10|6.42 µs|6.65 µs|0.97×|3/8|
|8 queries, 65,536 rows, D 128, k 10|1.968 ms|2.005 ms|0.98×|5/8|

These gaps are smaller than the measured variation. FAISS with automatic dispatch was faster still for the single L2 query at about 3.9 µs. Running BLAS unconditionally is a poor default for that input. The worst extension CV was 86.49% on forced FAISS L2 with D 63. All samples remain in the tables.

## Memory and add cost

For D 128, 10,000 queries and k 100, peak RSS was 30.55 MiB in Blood and 98.02 MiB for FAISS through Python, a 68.83% reduction. Extra RSS after loading inputs was 14.95 versus 42.80 MiB, a 65.08% reduction. At D 64, 100 queries and k 10, Blood instead used 39.89% more extra RSS, 4.00 versus 2.86 MiB. Changing tile shape kept the maximum fixed but can enlarge the block for small batches. The vector data itself takes the same space in both implementations.

Build cost can also matter. For 65,536 × 128 L2 the [automatic-run phase table](results/phases.md) shows a 5.33 ms median add for Blood versus 3.28 ms for FAISS. [Control phase times](results/dispatch/phases.md) are available separately. No query timing includes add.

![Process peak and incremental RSS on three automatic-dispatch workloads](results/memory.svg)

## Accuracy

The [primary preflight](results/checks.csv) is byte-identical to the previous 128 validation rows. The [threshold-zero control](results/dispatch/checks.csv) adds 36 rows with no ID differences. All five [unit test groups](results/tests.txt) passed. The [post-run audit](results/audit.txt) verified 1,120 samples, including checksum agreement at every sampled position. Previously saved Blood IDs matched throughout. Only the signed zero representation changed in three crafted IP score files, from −0 to +0.

The primary preflight covers all timed shapes and six additional tie and padding cases. It uses two incremental additions for each engine. Each run verifies shapes, sorted scores, distinct valid IDs, exact missing-neighbor sentinels and every score against its own returned ID. The oracle forms a full query tile against the database in float64, then uses partial selection and sorting, independent of the Blood heap and FAISS. L2 uses the norm identity in float64. The separate Blood scalar path sums squared differences in float32. The adapter calls the actual FAISS CPU index for every FAISS result.

|Seeded inputs only|Queries across k¹|Valid ranks inspected|ID positions differing from FAISS|Neighbor sets differing from FAISS|Sets below oracle optimum²|Max score error vs oracle|
|---|---:|---:|---:|---:|---:|---:|
|FAISS|125,378|4,525,988|0|0|2|6.91e−5|
|Blood BLAS|125,378|4,525,988|105|3|3|6.75e−5|
|Blood direct|5,378|85,988|0|0|0|1.17e−5|
|Blood scalar|5,378|85,988|2|0|0|5.80e−5|

¹ Counts one query for each requested k. Direct and scalar omit the 10,000-query sweep.  
² At least one sorted, recomputed true score differed from the optimal sorted scores by more than 1e−12. This stricter diagnostic is separate from the tolerance gate.

All returned scores passed an absolute tolerance of 1e−6 × D plus 3e−6 × |true score|. Sorted true scores of selected IDs must fall within twice this tolerance of the optimal scores. The FAISS-to-Blood rank score limit is four times the tolerance. The extra margin allows both float32 paths to round and to select different IDs at the boundary. These thresholds apply to the bounded synthetic data.

The three BLAS set differences were for L2, nq 10,000 and k 100. One occurred at D 16 and two at D 64. The worst true score displacement was 8.434e−6. FAISS also missed the strict optimum twice at D 16, with displacement below 9.75e−7. In the separate crafted IP test, all three Blood paths differed from FAISS on one of three sets at k 2. The true scores were identical. Blood breaks equal scores by ascending ID. The [unit tests](verify.blood) also check empty inputs, copied storage, a one-ULP IP difference, padding, odd tails and both tile boundaries.

## Workloads and timing

- The [upstream script](https://github.com/facebookresearch/faiss/blob/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f/benchs/bench_index_flat.py) uses IndexFlatL2, nb 10,000, D 16/32/64/128, nq 100/10,000 and k 1/10/100. It sets one OpenMP thread and the reservoir switch to 5. The effective loop count is 10. It discards two warm-ups and prints the mean and population standard deviation of eight calls, in **ms** for nq 100 and **seconds** for nq 10,000. [Stock stdout](results/stock.txt) comes from the unchanged script. Its [stderr](results/stock.stderr) records the Linux /proc/cpuinfo probe. Hardware identification uses sysctl separately.
- The [matched grid](results/cases.csv) retains all 24 search shapes, float32, upstream SyntheticDataset with seed 1338 and the same FAISS settings. Data generation is outside measurement. Files are saved once per shape and reused across k and methods. The dataset depends on nq. [Input hashes](results/inputs.csv) identify all 36 files. Extra L2 and IP cases span 1,024 to 65,536 rows, dimensions 17, 63, 64 and 128, batches of 1, 8, 32 and 2,048, and k of 7 or 10.
- FAISS selects its own kernel. The [dispatch rule](https://github.com/facebookresearch/faiss/blob/44f29b1cbd60a48af764a37d2eacf3fbe3bd004f/faiss/utils/distances.cpp#L651-L664) for these single-thread searches uses nq × D ≥ 128,000 for the BLAS branch, with possible specializations such as fused top-1. This includes all nq 10,000 cases and both 2,048-query cases. Other cases use the sequential branch. Blood paths are selected explicitly. Timing scalar and direct for nq 10,000 would repeat up to 12.8 billion component operations per call, so the large grid only compares FAISS with Blood BLAS. Direct and BLAS are both measured on the 2,048-query extension.
- Each matched round runs one fresh process per method and case, serially. The first method rotates each round. Each process loads the saved arrays, creates the index and adds the database in one call. There are two warm-ups per process. Timing covers output allocation and search, including the Python wrapper on FAISS. Imports, file reads, conversion, index creation, add, checksum reads and output release occur outside query timing. Results are consumed at a rotating rank after each call, including warm-ups. Microcases average 200 calls for nq 1 and three for nq 32 to limit timer noise. All others measure one call. Eight rounds yield eight samples per row. The stock script instead calls get_queries inside its timer and discards results.
- Reported latency is the median per batch in microseconds. Queries/s = nq × 1e6 / latency. Speedup = median FAISS latency / median Blood latency. CV = population standard deviation / mean of eight samples. There is no outlier removal. [Phase times](results/phases.md) include two warm-ups together. Reshape and contiguity checks on FAISS use views. Blood reads floats directly. A zero creation time can reflect a folded constructor or timer resolution.
- The [environment record](results/environment.txt) and [rerun check](results/recheck.txt) identify the same compiler and FAISS binary. The [linkage audit](results/linkage.txt) records final source hashes and system libraries. Both Blood binaries use `--release --opt 3`, with no fast-math override. FAISS comes from faiss-cpu 1.16.1. The wheel reports OPTIMIZE DD ARM_NEON MAC_METAL. Its exact C++ build command is unavailable. Both BLAS paths link Accelerate. Metal support is present in the wheel, but the test only constructs CPU indexes. BLOOD_THREADS, OMP_NUM_THREADS, OPENBLAS_NUM_THREADS and VECLIB_MAXIMUM_THREADS are all 1. The FAISS process also sets and checks its OpenMP limit.
- The [run log](results/run.log) records delays for busy periods. Before each group, total CPU must be below 340% on this ten-core Mac. The maximum for any process other than macOS mediaanalysisd must be below 95%. Total load counts that service. These snapshots reduce overlap with active jobs. They cannot rule out background activity during a group. No CPU affinity, fixed clock or exclusive host was available. The [control log](results/dispatch/run.log) and [stock log](results/stock.log) show the separate runs. Median process CPU time divided by wall time during warm-up and measurement was 0.999 for the main run and 1.000 for the controls. The maximum was 1.003 after rounding up. This is consistent with a single active core. Some calls suffered substantial preemption.

## Memory accounting

The [samples](results/samples.csv) record Darwin ru_maxrss in bytes at process initialization, after reading both files, after add and after search. Peak is the final high-water mark, extra is peak minus loaded high-water, and measured bytes per vector is (after add − loaded) / nb. Use the median of each within-process difference. Savings = 100 × (1 − Blood / FAISS) for the corresponding medians. A negative value means higher Blood usage. Fractions based on small deltas are noisy. A zero delta can indicate reuse under a previous peak. These are resident high-water readings, not isolated allocation counts.

Both indexes require **4 × D logical bytes per stored vector**, or 0% reduction in the raw vector payload. Process peaks include the input arrays, index copy, outputs, search scratch and runtime. Python, NumPy, wrapper and native library overhead inflate the FAISS starting point. Incremental measurements still include allocator effects and lazy library initialization. The matched comparison does not measure a standalone C++ process or establish a universal memory advantage.
