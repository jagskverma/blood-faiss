# IndexFlat in Blood

Exact CPU nearest-neighbor search over a contiguous row-major float32 database. The index owns its vectors. IDs are zero-based insertion positions. Every search visits every database row. Choose squared Euclidean distance (`l2`, smallest first) or inner product (`ip`, largest first).

[Native C++ comparison](NATIVE.md) · [Measurements](results/native/tables.md) · [Implementation decisions](DECISIONS.md) · [Notices](NOTICE.md) · [State](STATE.md)

Blood beat native C++ FAISS on all 24 upstream squared-L2 shapes by median latency on this Apple M5. Both engines used single-threaded Accelerate BLAS. The median speedup was 1.78×. Native FAISS won two of eight additional cases. See the [idle CPU protocol and Python overhead check](NATIVE.md).

[Earlier Python comparison](REPORT.md) · [Profile and optimization experiments](study/README.md) · [Original run](baseline/REPORT.md)

## Build and run

Tested on Apple Silicon macOS with Blood 0.0.25, store e480e909 and Xcode command line tools. Run from this directory. On the measurement host, add the compiler to PATH first.

```sh
blood --version
make
./build/flat
make test
```

The demo adds three points in two calls. For the origin, it returns IDs 2 and 0 with squared distances 0 and 1. The second query is (0, 1.8). Set `BLOOD=/path/to/blood` for a different compiler location. The standalone binary only links macOS system libraries.

### Search files

```text
./build/flat l2|ip scalar|direct|blas D NB NQ K database.f32 queries.f32
```

Use headerless little-endian float32 files on arm64. Supply exactly NB × D and NQ × D values. The CLI checks sizes, loads the full database, adds it once and prints CSV. It assigns ranks starting at 1. A missing neighbor has ID −1 and score +FLT_MAX for L2 or −FLT_MAX for IP.

For a standalone example with three database rows (1,0), (0,2), (0,0) and one query (1,0), run these commands.

```sh
printf '\000\000\200\077\000\000\000\000\000\000\000\000\000\000\000\100\000\000\000\000\000\000\000\000' > build/demo.x
printf '\000\000\200\077\000\000\000\000' > build/demo.q
./build/flat l2 direct 2 3 1 2 build/demo.x build/demo.q
./build/flat ip blas 2 3 1 2 build/demo.x build/demo.q
```

### Embed the index

Use [flat.blood](flat.blood) in a Blood package. Declare the `cblas_sgemm` symbol and Accelerate framework as in [package.blood](package.blood). Provide services in the package entry or a test.

```blood
provide { std.Unsafe } {
    provide { flat.Accelerate } {
        let index=flat.create(2,.L2)
        flat.add(mut index,[1.0f32,0.0,0.0,2.0])
        flat.add(mut index,[0.0f32,0.0])
        let out=flat.search(index,[1.0f32,0.0],2,.Direct)
        assert flat.size(index)==3
        assert out.ids==[0i64,2]
        assert out.distances==[0.0f32,1.0]
    }
}
```

- Use D from 1 through INT32_MAX and K ≥ 1. Partial rows violate the API contract. Empty databases and empty query batches work. Keep arrays and outputs within available RAM. Use trusted, finite, moderately scaled inputs. The CLI does not scan for NaNs or protect against excessive memory requests.
- Results are flat arrays of NQ × K float32 scores and signed 64-bit IDs. Offset `i*K+j` is rank j+1 for query i. Equal computed scores prefer smaller IDs. FAISS can order ties differently.
- `.Scalar` sums components from left to right. `.Direct` uses four four-lane SIMD accumulators per 16 components plus a scalar tail. Both compute L2 from differences. `.Blas` multiplies query and database blocks with Accelerate SGEMM. BLAS writes unscaled dot products. Blood compares eight scores at once and updates the heap in insertion order. L2 uses squared norms and clamps negative roundoff to zero. Large common offsets can erase small distances in this formula. Prefer direct subtraction for such data.
- All paths use a bounded worst-first heap per query, then sort the retained pairs in place. Scratch for the BLAS score block is at most 128 × 2048 floats, plus L2 norm vectors. For squared L2, 2 ≤ K ≤ 1024, K ≤ NB and NB ≤ 2³², each heap entry combines the score bits and the 32-bit ID in one 64-bit key. Other inputs use the general two-array heap. The index stores 4D bytes of logical data per vector. The result costs 12 bytes per requested neighbor. Allocator capacity and runtime memory are additional.
- Scope is CPU flat search. No GPU, training, quantization, approximate search, selectors, persistence or arbitrary external IDs.

## Reproduce the comparison

For the [native C++ comparison](NATIVE.md#reproduce), run the setup below through `make check`, then use `make native`, `make native-long` and `make native-report`. The remaining commands below reproduce the earlier Python comparison.

The optional suite uses Python 3.12, uv and a pinned upstream checkout. The CLI and Blood tests require none of these. Use one run at a time. The commands regenerate files under `build/` and overwrite corresponding reports in `results/`.

```sh
mkdir -p build results
git clone --depth 1 --branch v1.16.1 https://github.com/facebookresearch/faiss.git build/upstream
test "$(git -C build/upstream rev-parse HEAD)" = 44f29b1cbd60a48af764a37d2eacf3fbe3bd004f
uv venv --python 3.12 .venv
uv pip install -r comparison/requirements.txt
make check
make bench
make stock
make dispatch
make report
make compare
.venv/bin/python comparison/audit.py
```

Skip the clone and environment setup when reusing this workspace. `make check` generates seeded files, exports FAISS and Blood results and verifies them against a float64 oracle. `make bench` repeats that gate and runs eight interleaved rounds. `make stock` runs the pinned upstream Python script unchanged. Its Linux CPU probe emits an expected diagnostic on macOS. After check or bench, `make dispatch` reuses the saved files for an additional threshold-zero comparison wherever FAISS would normally take its direct path. `make report` builds only the Blood report generator and works offline on the saved CSV files. `make compare` combines the two BLAS runs with the previous measurements. The final audit uses the saved preflight files in build/ to recheck the timed checksums.

Timing needs permission to run `/bin/ps`. Each matched group and the start of the stock run wait when total CPU use reaches 340% on this ten-core machine or any process except macOS mediaanalysisd reaches 95%. The total includes that service. The host remains shared. See [measurement limits](REPORT.md) before interpreting differences.
