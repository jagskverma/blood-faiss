# BLAS profiling and experiments

The starting point is [the original Blood source](../baseline/flat.blood.txt). Its SHA-256 matches the original [linkage record](../baseline/results/linkage.txt). See the [current comparison](../REPORT.md) for final timings. All candidate search loops, heap operations, vector intrinsics, clocks and worker measurements are Blood.

## Where the time went

macOS sample collected two-second main-thread profiles at 1 ms intervals, D 64, 10,000 queries over 10,000 rows, after allowing the worker to start. The wheel exports some function names. Many instruction addresses in Accelerate and the optimized Blood executable have no symbols. The excerpts preserve the main-thread sample count, representative calls and frequent program counters. These counts describe sampled stacks, not precise time intervals.

|k|FAISS samples in reservoir add_results / main thread|FAISS stack excerpt|Blood stack excerpt|
|---:|---:|---|---|
|1|Separate top-1 path|[FAISS](profiles/faiss-1.txt)|[Blood](profiles/before-1.txt)|
|10|955 / 1,477|[FAISS](profiles/faiss-10.txt)|[Blood](profiles/before-10.txt)|
|100|1,179 / 1,565|[FAISS](profiles/faiss-100.txt)|[Blood](profiles/before-100.txt)|

For finer attribution, an isolated build accumulates Blood clock readings around each matrix multiply and each per-tile score loop. Setup includes norms and block allocation. Scan includes scaling, L2 correction, candidate filtering and heap maintenance. Final heap sorting, result allocation, reporting and process start are outside these stage timers. The first [before](stages-before.csv) and [after](stages-after.csv) probes include two warm-ups followed by five searches per shape. Early stack sampling and stage probing overlapped, so use the later [paired measurements](paired.csv) for time comparisons. The release binary has no stage instrumentation.

## Candidate selection

All trials used 1,024 saved queries from the D 64, nq 10,000 workload. Before timing, each variant had to reproduce every float and ID byte from the original search for k 1, 10 and 100. Each round had two warm-ups and three measured calls. Variant order rotated over three rounds. Divide query_ns by three for one batch. These short screens ran on a busy host. The independent eight-round comparison is the performance test.

- [Score scaling and database width](tiles.csv). The mask variant compares eight scores per step using Blood SIMD. It walks the set bits from the lowest lane, rechecking the heap cutoff. The unit variant has SGEMM return unscaled dot products. Blood computes the sign or factor of two during filtering. db512, db2048 and db4096 change the number of database rows in a tile from the original 1,024.
- [Tile shape and heap](selection.csv). tW×H names give database rows W and query rows H. The packed variant combines a nonnegative L2 float and an unsigned 32-bit ID in one ordered 64-bit key. The first k entries form a heap from the bottom up. After search, in-place sorting decodes each pair. The generic heap covers IP, padding, very large IDs and large k.
- [Finalists](finalists.csv). p variants combine the packed heap and new tile shapes. At k 1, 10 and 100, p2048x128 took 3.49, 5.17 and 19.21 ms per batch at the median. The wider p4096x256 took 3.38, 5.00 and 21.87 ms and needed four times the maximum scratch space. The release keeps the original 1 MiB bound. The final code shares candidate insertion between vector and scalar tails.

The build scripts generate temporary candidate sources under build/ with a .txt suffix so the Blood compiler does not load them into the product package. They stage an individual candidate as flat.blood for each isolated executable. The trial kernels are preserved in [mask.txt](mask.txt), [packed.txt](packed.txt) and [trials.py](trials.py). The shipping implementation is [flat.blood](../flat.blood).

## Replay

Run from faiss/ after the [environment setup](../README.md#reproduce-the-comparison). These commands overwrite the local study measurements. Run one task at a time. The optional sampler requires macOS permission to sample child processes.

```sh
make check
sh study/replay.sh
sh study/sample.sh
```

For only the paired profile, use these commands after make check.

```sh
sh study/build.sh baseline/flat.blood.txt stages-before profile
sh study/build.sh flat.blood stages-after profile
sh study/paired.sh
```
