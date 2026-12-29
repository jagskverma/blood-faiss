"""Optional CPU FAISS comparison. Run from faiss/ via build/lab."""
import os
import resource
import sys
from pathlib import Path
from time import perf_counter_ns as clock, process_time_ns as cpu

import faiss
import numpy as np
from faiss.contrib.datasets import SyntheticDataset

for key in ("VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    assert os.environ.get(key) == "1", key
faiss.omp_set_num_threads(1)
assert faiss.omp_get_max_threads() == 1
assert faiss.__version__ == "1.16.1"
assert faiss.cvar.distance_compute_blas_threshold == 128000
faiss.cvar.distance_compute_min_k_reservoir = 5


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def worker(name, metric, nb, d, nq, k, count):
    faiss.cvar.distance_compute_blas_threshold = 0 if name.startswith("forced-") else 128000
    prefix = "build/" + name
    init = peak()
    start = clock()
    xb = np.fromfile(prefix + ".x", np.float32)
    xq = np.fromfile(prefix + ".q", np.float32)
    loaded = clock()
    xb = np.ascontiguousarray(xb.reshape(nb, d))
    xq = np.ascontiguousarray(xq.reshape(nq, d))
    converted = clock()
    base = peak()
    t = clock()
    index = (faiss.IndexFlatL2 if metric == "l2" else faiss.IndexFlatIP)(d)
    made = clock()
    if count == 0:
        index.add(xb[:nb//2])
        index.add(xb[nb//2:])
        D, I = index.search(xq, k)
        D.tofile(f"{prefix}-{k}-faiss.dist")
        I.tofile(f"{prefix}-{k}-faiss.ids")
        return
    index.add(xb)
    added = clock()
    stored = peak()
    warm = timed = checksum = 0
    value = 0.
    before = cpu()
    wall = clock()
    for i in range(count + 2):
        a = clock()
        D, I = index.search(xq, k)
        elapsed = clock() - a
        if i < 2:
            warm += elapsed
        else:
            timed += elapsed
        j = (i*7919) % I.size
        checksum += int(I.flat[j])
        value += float(D.flat[j])
        del D, I
    elapsed = clock()-wall
    used = cpu()-before
    high = peak()
    stats = (loaded-start, converted-loaded, made-t, added-made, warm,
             timed, init, base, stored, high, checksum, value, used, elapsed)
    Path("build/stats").write_text(",".join(map(str, stats)))


if __name__ == "__main__":
    worker(*sys.argv[1:3], *map(int, sys.argv[3:]))
