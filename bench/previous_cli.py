"""Direct BloodLite comparison. Check reference outputs before reporting speed."""
from pathlib import Path
import json,os,subprocess,sys
from cli import bench_cli,digest
previous,current,oracle_data,dest=map(Path,sys.argv[1:])
os.environ.update(TZ='UTC', LC_ALL='C')
expected=json.loads(oracle_data.read_text())
assert expected['bloodlite_sha256']==digest(current.read_bytes())
assert expected['source_id'].startswith('3.55.0|')
data={'affinity':sorted(os.sched_getaffinity(0)), 'repetitions':21, 'warmups':3}
for k,path in [('previous',previous),('current',current)]:
    data[k]={'sha256':digest(path.read_bytes()),'version':subprocess.check_output([path.resolve(),'-version']).decode().strip()}
assert data['previous']['version']!=data['current']['version']
rows=bench_cli(previous.resolve(),current.resolve(),21,3,None)
for r,ref in zip(rows,expected['workloads'],strict=True):
    assert r['id']==ref['id'] and r['exact'] and ref['exact']
    for k in ('reference','seed_sha256','sql_sha256'):
        assert r[k]==ref[k],(r['id'],k)
    r['previous']=r.pop('sqlite')
    r['current']=r.pop('bloodlite')
    del r['ratio']
    r['speedup']=r['previous']['median_ms']/r['current']['median_ms']
data['workloads']=rows
dest.write_text(json.dumps(data,indent=2)+'\n')
print(sum(r['speedup']>1 for r in rows),'of',len(rows),'faster than previous')