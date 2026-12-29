"""Independent post-run checks on the Blood-produced measurements."""
import csv
import sys
import hashlib
from collections import defaultdict
from pathlib import Path
from statistics import median
from struct import Struct
from xml.etree import ElementTree


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def digest(path, code, positions):
    codec = Struct(code)
    total = 0
    with path.open('rb') as f:
        for j in positions:
            f.seek(codec.size * j)
            total += codec.unpack(f.read(codec.size))[0]
    return total


def check(folder, control, native=False):
    cases = read(folder/'cases.csv')
    samples = read(folder/'samples.csv')
    checks = read(folder/'checks.csv')
    expected_checks = {(c["name"],c["k"],m) for c in cases for m in c["methods"].split("+")}
    if native:
        assert expected_checks == {(r["name"],r["k"],r["method"]) for r in checks}
    assert len(checks) == (len(expected_checks) if native else 36 if control else 128)
    for row in read(folder/'inputs.csv'):
        data = Path(row['file']).read_bytes()
        assert len(data) == int(row['bytes'])
        assert hashlib.sha256(data).hexdigest() == row['sha256']
    expected = {(c['name'],c['k'],m): c for c in cases if c['calls'] != '0'
                for m in c['methods'].split('+')}
    groups = defaultdict(list)
    for r in samples:
        key = (r['name'],r['k'],r['method'])
        order = expected[key]['methods'].split('+')
        assert order[(int(r['round'])+int(r['position'])) % len(order)] == r['method']
        if native:
            assert r['calls'] == expected[key]['calls']
            assert float(r['pre_busy_pct']) <= 10 and float(r['background_pct']) <= 10
            assert 0.95 <= int(r['cpu_ns']) / int(r['wall_ns']) <= 1.05
        else:
            assert float(r['total_pct']) < 340 and float(r['load_pct']) < 95
        assert 0 < int(r['init_rss']) <= int(r['loaded_rss']) <= int(r['added_rss']) <= int(r['peak_rss'])
        assert 0 < int(r['query_ns']) <= int(r['wall_ns']) - int(r['warm2_ns'])
        groups[key].append(r)
    assert set(groups) == set(expected)
    times = {}
    for (name,k,method), rows in groups.items():
        assert [int(x['round']) for x in rows] == list(range(8))
        c = expected[name,k,method]
        prefix = Path(f'build/{name}-{k}-{method}')
        positions = [(i*7919) % (int(k)*int(c['nq'])) for i in range(int(c['calls'])+2)]
        ids = digest(prefix.with_suffix('.ids'), '<q', positions)
        scores = digest(prefix.with_suffix('.dist'), '<f', positions)
        for x in rows:
            assert ids == int(x['checksum']) and abs(scores-float(x['value'])) < 1e-6
        times[name,k,method] = median(int(x['query_ns'])/int(x['calls'])/1000 for x in rows)
    verified = set()
    report = 'details.md' if native else 'tables.md'
    for line in (folder/report).read_text().splitlines():
        if not line.startswith('|') or line.startswith(('|Case','|---')):
            continue
        v = line.split('|')
        key = tuple(v[1:4])
        assert abs(times[key]-float(v[4])) < 0.005001
        if not native:
            assert abs(times[key[:2]+('faiss',)]/times[key]-float(v[7])) < 0.005001
        verified.add(key)
    assert verified == set(groups)
    if native:
        rows = [line.split('|') for line in (folder/'tables.md').read_text().splitlines()
                if line.startswith(('|l2|','|ip|'))]
        for c, cells in zip(cases, rows, strict=True):
            assert cells[1:6] == [c[field] for field in ('metric','nb','d','nq','k')]
            key = c['name'], c['k']
            cpp, py, blood = (times[(*key,m)] for m in ('cpp','faiss','blas'))
            default = times.get((*key,'default'), cpp)
            if (*key,'default') in times:
                assert abs(default-float(cells[7])) < 0.005001
            else:
                assert cells[7] == 'shared'
            for col, value in [(6,cpp),(8,py),(9,blood),(10,cpp/blood),(11,default/blood)]:
                assert abs(value-float(cells[col].removesuffix('×'))) < 0.005001
    cpu = [int(x['cpu_ns'])/int(x['wall_ns']) for x in samples]
    print(folder, len(samples), 'samples,',len(groups),'rows. Input hashes, rotation, checksums, times and ratios verified.')
    print('CPU/wall median',round(median(cpu),4),'range',round(min(cpu),4),round(max(cpu),4))


def native_check(folder, expected):
    check(folder, False, True)
    load = read(folder/'load.csv')
    accepted = {}
    for r in load:
        dt = int(r['elapsed_ns'])
        assert 400 <= int(r['pre_ticks']) <= 600
        bg = float(r['total_busy_pct']) - 10*int(r['child_cpu_ns'])/dt
        assert abs(bg-float(r['background_pct'])) < 1e-6
        valid = r['cpu_ok']=='true' and bg<=10 and .8 <= int(r['group_ticks'])*1e6/dt <= 1.2
        assert valid == (r['accepted']=='true')
        if valid:
            key = r['name'],r['k'],r['round']
            assert key not in accepted
            accepted[key] = r
    assert len(accepted) == expected
    samples = read(folder/'samples.csv')
    assert set(accepted) == {(r['name'],r['k'],r['round']) for r in samples}
    for r in samples:
        group = accepted[r['name'],r['k'],r['round']]
        assert all(r[field] == group[field] for field in ('pre_busy_pct','background_pct','waits'))
    print(len(accepted),'accepted groups and',len(load)-len(accepted),'retries checked')
    for c in read(folder/'cases.csv'):
        for ext in ('.ids','.dist'):
            prefix = 'build/'+c['name']+'-'+c['k']+'-'
            assert Path(prefix+'faiss'+ext).read_bytes()==Path(prefix+'cpp'+ext).read_bytes()
    print('All native and Python FAISS results match byte for byte at reservoir switch 5')
    if expected == 256:
        ElementTree.parse(folder/'relative.svg')


if __name__ == '__main__' and sys.argv[1:]==['native']:
    native_check(Path("results/native"), 256)
    native_check(Path("results/native/long"), 144)
elif __name__ == '__main__':
    check(Path('results'),False)
    check(Path('results/dispatch'),True)
    assert sum(line.startswith('search k=') for line in Path('results/stock.txt').read_text().splitlines()) == 24
    for name in ('speed','memory','blas'):
        ElementTree.parse(f'results/{name}.svg')
    print('24 stock rows and 3 SVG files verified.')
