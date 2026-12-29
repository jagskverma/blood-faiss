"""Generate upstream fixtures and audit all ranks independently in float64."""
import csv
import hashlib
import sys
from pathlib import Path

from adapter import np, SyntheticDataset, worker

folder = Path(sys.argv[2])
cases = list(csv.DictReader(open(folder/'cases.csv')))
groups = {}
for c in cases:
    groups.setdefault(c['name'], []).append(c)


def prepare():
    with open(folder/"inputs.csv", "w") as f:
        print("file,bytes,sha256", file=f)
        for name, group in groups.items():
            c = group[0]
            d, nb, nq = (int(c[s]) for s in ("d", "nb", "nq"))
            if name.startswith("forced-native-"):
                # Reuse the exact primary inputs without touching the earlier exports.
                base = name.removeprefix("forced-native-")
                hashes = {r['file']: r['sha256'] for r in csv.DictReader(open('results/inputs.csv'))}
                arrays = []
                for ext in ("x", "q"):
                    src = Path(f"build/{base}.{ext}")
                    assert hashlib.sha256(src.read_bytes()).hexdigest() == hashes[str(src)]
                    arrays.append(np.fromfile(src, np.float32).reshape(-1, d))
                x, q = arrays
                assert x.shape == (nb,d) and q.shape == (nq,d)
            elif name.startswith("forced-"):
                base = name.removeprefix("forced-")
                if base[0].isdigit():
                    base = "stock-" + base
                x, q = [np.fromfile(f"build/{base}.{ext}", np.float32).reshape(-1,d)
                        for ext in ("x","q")]
                assert x.shape == (nb,d) and q.shape == (nq,d)
            elif name.startswith("ties"):
                x = np.array([[1, 0], [1, 0], [0, 1], [-1, 0],
                              [1.00000012, 0], [0, 0]], np.float32)
                q = np.array([[0, 0], [1, 0], [0, -1]], np.float32)
            else:
                ds = SyntheticDataset(d, 0, nb, nq, seed=1338)
                x, q = ds.get_database(), ds.get_queries()
            for ext, a in [('x', x), ('q', q)]:
                path = Path(f"build/{name}.{ext}")
                a.tofile(path)
                print(f"{path},{a.nbytes},{hashlib.sha256(path.read_bytes()).hexdigest()}", file=f)
    for c in cases:
        worker(c['name'], c['metric'], *(int(c[s]) for s in ('nb','d','nq','k')), 0)


def validate(name, group, log):
    c = group[0]
    d, nb, nq = (int(c[s]) for s in ("d", "nb", "nq"))
    x, q = [np.fromfile(f"build/{name}.{s}", np.float32).reshape(-1,d).astype(np.float64)
            for s in ('x','q')]
    l2 = c['metric'] == 'l2'
    sign = 1 if l2 else -1
    outputs = {}
    stats = {}
    for case in group:
        k = int(case['k'])
        for method in case['methods'].split('+'):
            prefix = f'build/{name}-{k}-{method}'
            ids = np.fromfile(prefix+'.ids', np.int64).reshape(nq,k)
            ds = np.fromfile(prefix+'.dist', np.float32).reshape(nq,k) * sign
            h = min(nb, k)
            assert (ids[:, h:] == -1).all() and (ds[:, h:] == np.finfo('f').max).all()
            ids, ds = ids[:, :h], ds[:, :h]
            assert ((ids >= 0) & (ids < nb)).all() and np.isfinite(ds).all()
            assert (np.diff(np.sort(ids, axis=1), axis=1) > 0).all()
            assert (np.diff(ds, axis=1) >= 0).all()
            outputs[k,method] = ids, ds
            stats[k,method] = [0, 0, 0, 0., 0., 0.]
    # Score comparisons use a per-dimension absolute floor for cancellation
    # near zero, plus a relative tolerance on the true score.
    for start in range(0, nq, 256):
        sl = slice(start, start+256)
        a = q[sl]
        scores = a @ x.T
        if l2:
            scores *= -2
            scores += np.sum(a*a, axis=1)[:,None]
            scores += np.sum(x*x, axis=1)
        else:
            scores *= -1
        top = min(nb,max(k for k,_ in outputs))
        rank = np.argpartition(scores, top-1, axis=1)[:, :top]
        exact = np.sort(np.take_along_axis(scores, rank, axis=1), axis=1)
        for (k,method), (ids,ds) in outputs.items():
            truth = np.take_along_axis(scores, ids[sl], axis=1)
            best = exact[:, :k]
            err = abs(ds[sl]-truth)
            gap = abs(np.sort(truth,axis=1)-best)
            tol = 1e-6*d + 3e-6*abs(best)
            assert (err <= 1e-6*d+3e-6*abs(truth)).all(), (name,k,method,err.max())
            assert (gap <= 2*tol).all(), (name,k,method,gap.max())
            ref, refd = outputs[k,'faiss']
            delta = abs(ds[sl]-refd[sl])
            assert (delta <= 4*tol).all()
            v = stats[k,method]
            v[0] += int((ids[sl]!=ref[sl]).sum())
            v[1] += int(np.any(np.sort(ids[sl],axis=1)!=np.sort(ref[sl],axis=1),axis=1).sum())
            v[2] += int(np.any(gap>1e-12,axis=1).sum())
            for j, field in enumerate([err, gap, delta],3):
                v[j] = max(v[j], float(field.max(initial=0)))
    for (k, method), v in stats.items():
        print(name,k,method,nq,min(k,nb)*nq,*v,sep=',',file=log,flush=True)


if sys.argv[1] == "prepare":
    prepare()
else:
    with open(folder/'checks.csv','w') as log:
        print("name,k,method,nq,valid_ranks,rank_ids_vs_faiss,sets_vs_faiss,sets_suboptimal,max_score_error,max_sorted_true_gap,max_delta_faiss",file=log)
        for name, group in groups.items():
            validate(name, group, log)
