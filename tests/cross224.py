"""Cross-check browser-generated layouts against the packaged server boards."""
import hashlib
import json
from pathlib import Path
from random import Random
import statistics
import subprocess
import sys
from time import perf_counter

from competitive224 import SIZE, board

def check(js):
    seeds = json.loads((js/'catalog224-seeds.js').read_text().split('=',1)[1].strip().rstrip(';'))
    family_examples = {}
    for index,seed in enumerate(seeds):
        family_examples.setdefault(seed//100000,index)
    indices = sorted(set(family_examples.values()) | {0,SIZE-1} | set(Random(224).sample(range(SIZE),1000)))
    program = """
const [dir,ids]=process.argv.slice(1);
const {createHash}=require('node:crypto');
for(const f of ['shapes224-data','generator224','catalog224-seeds','competitive224'])require(dir+'/'+f);
for(const id of JSON.parse(ids)){
 const t=performance.now(), b=Competitive224.board(id), ms=performance.now()-t;
 const cells=b.paths.map(p=>[p.dir,p.cells,!!p.ultra]);
 const digest=createHash('sha256').update(JSON.stringify([b.w,b.h,b.seed,b.silhouette,cells])).digest('hex');
 console.log(JSON.stringify([id,ms,digest]));
}
"""
    results = subprocess.check_output(['node','-e',program,str(js.resolve()),json.dumps(indices)],text=True)
    gen_times, server_times = [], []
    for line in results.splitlines():
        i,gen_ms,expected=json.loads(line)
        start=perf_counter()
        p,_=board(i)
        server_times.append(1000*(perf_counter()-start))
        rows=[[path['dir'],path['cells'],path['ultra']] for path in p['paths']]
        payload=json.dumps([p['w'],p['h'],p['seed'],p['silhouette'],rows],separators=(',',':'),ensure_ascii=False)
        assert hashlib.sha256(payload.encode()).hexdigest()==expected, i
        gen_times.append(gen_ms)
    print(json.dumps(dict(boards=len(gen_times),families=len(family_examples),
        browser_ms=[statistics.median(gen_times),statistics.quantiles(gen_times,n=20)[18],max(gen_times)],
        server_ms=[statistics.median(server_times),statistics.quantiles(server_times,n=20)[18],max(server_times)])))

if __name__=='__main__':
    check(Path(sys.argv[1]))
