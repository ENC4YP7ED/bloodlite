#!/usr/bin/env python3
"""Measure elapsed and summed CPU time for the same in-process workloads."""
from pathlib import Path
import tempfile, subprocess, sys, os, json
from itertools import permutations
from cli import stats,digest
from embedded import work
if len(sys.argv)!=5:raise SystemExit('cpu.py sqlite-client client068 candidate result.json')
clients=dict(zip(['sqlite','v068','candidate'],map(Path,sys.argv[1:4])))
orders=list(permutations(clients))
result=dict(warmups=3,repetitions=18,affinity=sorted(os.sched_getaffinity(0)),client_sha256={k:digest(x.read_bytes()) for k,x in clients.items()},order=orders*3,workloads=[],load_before=os.getloadavg())
for kind,label,n,units in work:
    samples={k:[] for k in clients}
    baseline=None
    for i in range(-3,18):
        for k in orders[i%len(orders)]:
            with tempfile.TemporaryDirectory(dir='.') as tmp:
                p=subprocess.run([clients[k].resolve(),kind,str(n),str(units)],cwd=tmp,capture_output=True,timeout=60,check=True)
                if p.stderr:raise RuntimeError(p.stderr[:200])
                hashes={name:digest((Path(tmp)/name).read_bytes()) for name in ('rows.bin','image.db')}
                if baseline is None:baseline=hashes
                if baseline!=hashes:raise AssertionError((k,i,hashes))
                if i>=0:samples[k].append([int(t)/1e6 for t in p.stdout.split()])
    item=dict(id=f'{kind}{n}',label=label,units=units,output_sha256=baseline)
    for k,values in samples.items():
        item[k]={}
        for j,metric in enumerate(['wall','cpu']):
            s=stats([v[j] for v in values])
            s['median_us_per_op']=s['median_ms']*1000/units
            item[k][metric]=s
    result['workloads'].append(item)
    print(item['id'],*[round(item[k][metric]['median_us_per_op'],4) for k in clients for metric in ('wall','cpu')],flush=True)
result['load_after']=os.getloadavg()
Path(sys.argv[4]).write_text(json.dumps(result,indent=2)+'\n')
