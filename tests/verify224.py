"""Verify every shipped board against the browser-build fingerprints and masks.

From the server directory:
    PYTHONPATH=. python tests/verify224.py ../game/js ../work/selected.json
Pass the browser JS directory and the optional build fingerprint manifest.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import mean
from time import perf_counter
import json
import sys

from competitive224 import SIZE, board

def load_js(path):
    return json.loads(path.read_text().split('=',1)[1].strip().rstrip(';'))

def verify(js_dir, evidence=None):
    masks = load_js(js_dir/'shapes224-data.js')
    seeds = load_js(js_dir/'catalog224-seeds.js')
    assert len(seeds) == len(set(seeds)) == SIZE
    start = perf_counter()
    fingerprints, families = set(), Counter()
    exits, peaks, degrees, depths, coverage, lengths = Counter(), [], [], [], [], []
    for index in range(SIZE):
        p, dependencies = board(index)
        paths, w, h = p['paths'], p['w'], p['h']
        name, mw, mh, bits = masks[p['seed']//100000]
        assert p['seed'] == seeds[index] and p['boardId'] == index and p['silhouette'] == name, index
        assert (w,h) == (mw,mh) and len(paths) == len(dependencies) == 200, index
        families[name] += 1
        special = [path for path in paths if path['ultra']]
        assert len(special) == 1, index
        used = {tuple(cell) for path in paths for cell in path['cells']}
        assert len(used) == sum(len(path['cells']) for path in paths), index
        assert all(bits[y*w+x] == '1' for x,y in used), index
        for x,y in special[0]['cells']:
            assert all((x+dx,y+dy) in used for dx,dy in ((0,-2),(0,2),(-2,0),(2,0),
                (0,-1),(0,1),(-1,0),(1,0),(-1,-1),(-1,1),(1,-1),(1,1))), index
        left, top = min(x for x,_ in used), min(y for _,y in used)
        canonical = []
        for path in paths:
            cells, d = path['cells'], path['dir']
            assert len(cells) >= 2, index
            x,y = cells[0]
            a,b = cells[1]
            assert (x-a,y-b) == {'R':(1,0),'L':(-1,0),'D':(0,1),'U':(0,-1)}[d], index
            assert all(abs(x-a)+abs(y-b)==1 for (x,y),(a,b) in zip(cells,cells[1:])), index
            canonical.append(d+''.join(chr(33+x-left)+chr(33+y-top) for x,y in cells))
        canonical.sort()
        digest = sha256(json.dumps(canonical,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        assert digest not in fingerprints and (evidence is None or digest == evidence[index]['hash']), index
        fingerprints.add(digest)
        rev = [[] for _ in paths]
        pending = list(map(len, dependencies))
        for i,hits in enumerate(dependencies):
            for j in hits:
                rev[j].append(i)
        degrees.append(sum(pending)/200)
        q = [i for i,n in enumerate(pending) if not n]
        assert 1 <= len(q) <= 3, index
        exits[len(q)] += 1
        peak, layer = len(q), [1]*200
        for k,i in enumerate(q):
            for j in rev[i]:
                layer[j] = max(layer[j], layer[i]+1)
                pending[j] -= 1
                if not pending[j]:
                    q.append(j)
            peak = max(peak,len(q)-k-1)
        assert len(q) == 200, index
        peaks.append(peak)
        depths.append(max(layer))
        coverage.append(len(used)/bits.count('1'))
        lengths.append(len(used)/200)
    assert len(fingerprints) == SIZE and len(families) > 100
    print(json.dumps(dict(verified=SIZE,unique=len(fingerprints),solvable=SIZE,exactly200=SIZE,
        families=len(families), perFamily=[min(families.values()),max(families.values())],
        exits=dict(exits), peak=mean(peaks), degrees=mean(degrees), depth=mean(depths),
        coverage=[min(coverage),mean(coverage),max(coverage)],length=mean(lengths),
        durationSeconds=perf_counter()-start),indent=2))

if __name__=='__main__':
    verify(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv)>2 else None)
