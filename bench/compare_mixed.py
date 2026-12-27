"""Alternate two BloodLite builds on identical requests and verify against SQLite data."""
import cli, mixed_order, json, os, sys
from pathlib import Path
prev,curr,oracle,dest=map(Path,sys.argv[1:])
os.environ.update(TZ='UTC', LC_ALL='C')
expected=json.loads(oracle.read_text())
assert expected['bloodlite_sha256']==cli.digest(curr.read_bytes())
assert expected['source'].startswith('3.55.0|')
cli.suite=mixed_order.workload
rows=cli.bench_cli(prev.resolve(),curr.resolve(),16,4,None)
assert len(rows)==len(expected['workloads'])==18
for r,ref in zip(rows,expected['workloads'],strict=True):
    assert r['id']==ref['id'] and r['exact'] and ref['exact']
    for k in ('reference','seed_sha256','sql_sha256'):
        assert r[k]==ref[k],(r['id'],k)
    r['previous']=r.pop('sqlite')
    r['current']=r.pop('bloodlite')
    del r['ratio']
    r['speedup']=r['previous']['median_ms']/r['current']['median_ms']
obj=dict(previous_sha256=cli.digest(prev.read_bytes()),current_sha256=cli.digest(curr.read_bytes()),reps=16,warmups=4,workloads=rows,affinity=sorted(os.sched_getaffinity(0)))
dest.write_text(json.dumps(obj,indent=2)+'\n')
