"""Compare raw numeric query plans and database bytes on every reopen.

Run with python3 numeric_compare.py /path/to/sqlite3 /path/to/bloodlite [report.json].
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import random
import subprocess
import sys

reference,candidate=[Path(p).resolve() for p in sys.argv[1:3]]

def setup(n,nd,nr,ns,keys):
    rng=random.Random(3107+n)
    rows=[f"({i},{i%nd},{(i*7)%nr},{(i*11)%ns},'V{i}')" for i in range(1,n+1)]
    rng.shuffle(rows)
    ddl='CREATE TABLE samples(id INTEGER PRIMARY KEY,d INTEGER,r INTEGER,s INTEGER,tag TEXT);'
    ddl+='INSERT INTO samples VALUES '+','.join(rows)+';'
    for i,cols in enumerate(keys):
        ddl+=f'CREATE INDEX sample_{i} ON samples({cols});'
    return ddl+'ANALYZE;SELECT rowid,* FROM sqlite_stat1;'

def cases():
    predicates=['','d=1','d>0','d>=1 AND d<=2','2>d','d BETWEEN 1 AND 2',
                'r=2','s=2','d IN (1,2)','d=1 AND r=2','d=1 AND r>=2',
                'd=1 AND s=2','r=2 OR s=2','d=1 OR s=1','d=1 AND r BETWEEN 1 AND 5',
                'r>2','r<3 AND r>1','r IN (1,2,3)','r=2 AND s=1','d=1 OR d=2',
                'd IS NULL','d IS NOT NULL','r IS NOT NULL','r=2 AND d>0',
                'd=1 ORDER BY r DESC','d=1 ORDER BY id','d>0 ORDER BY d',
                'd=1 AND r=2 AND s=2','id=2','id>2','id BETWEEN 2 AND 5',
                'd=1 ORDER BY s','r=2 ORDER BY d','r=2 ORDER BY s','s IN (1,2,3)']
    for projection in ['*','id,d','d,r','count(*)']:
        for predicate in predicates:
            yield 'SELECT '+projection+' FROM samples'+(' WHERE '+predicate if predicate else '')+';'

def execute(exe,path,sql,read):
    args=['-readonly','-cmd','.explain off'] if read else []
    p=subprocess.run([exe,*args,path,sql],capture_output=True,timeout=15)
    return p.returncode,p.stdout,p.stderr

def excerpt(result):
    return [result[0],*(s[:160].decode('utf-8','replace') for s in result[1:])]

def check(q):
    sql,kind=q
    a=execute(reference,left,sql,True)
    b=execute(candidate,right,sql,True)
    if a==b and a[0]==0:return None
    return dict(case=label,kind=kind,sql=sql,expected=excerpt(a),got=excerpt(b))

def digest(path):
    return sha256(path.read_bytes()).hexdigest() if path.exists() else None

default=('d','r','s','d,r')
scenarios=[(6,2,4,5,default),(32,4,21,32,default),(96,1,1,25,default),
           (120,3,15,90,default),(128,8,41,97,('d,r DESC','s DESC')),
           (139,3,13,67,('d,r DESC',)),(160,2,11,101,('d DESC','r','s'))]
scenarios+=[(25,2,7,23,('d','r','s','r,s')), (192,4,91,59,('d','r','s','d,r','r,s')),(125,8,7,7,('d,r','r,s','d,s')),(80,1,80,40,('d','r','d,s')), (64,10,6,36,('d,s DESC','r','d,r'))]
failures=[]
images=[]
N=0
with TemporaryDirectory() as tmp:
    for label,params in enumerate(scenarios):
        left=Path(tmp)/f'oracle{label}.db'
        right=Path(tmp)/f'blood{label}.db'
        sql=setup(*params)
        a=execute(reference,left,sql,False)
        b=execute(candidate,right,sql,False)
        result=dict(case=label,reference=digest(left),candidate=digest(right),streams=a==b and a[0]==0)
        if not result['streams']:
            result.update(expected=excerpt(a),got=excerpt(b))
        queries=[(prefix+sql,kind) for sql in cases() for prefix,kind in [("EXPLAIN QUERY PLAN ","plan")]]
        with ThreadPoolExecutor(max_workers=4) as pool:
            failures.extend(r for r in pool.map(check,queries) if r)
        N+=len(queries)
        result['unchanged']=result['reference']==digest(left) and result['candidate']==digest(right)
        result['exact']=result['unchanged'] and result['streams'] and result['reference']==result['candidate'] and bool(result['reference'])
        images.append(result)
# Exercise the ordinary estimates before ANALYZE and pass the rows through
# different shell renderers without transforming either byte stream.
ddl="CREATE TABLE light(k,v); CREATE INDEX light_k ON light(k);"
plans=['SELECT 1','SELECT 1 ORDER BY 1','VALUES (1),(2)','VALUES (1,2),(3,4),(5,6)',
       'SELECT * FROM light','SELECT * FROM light WHERE rowid=3',
       'SELECT * FROM light WHERE rowid IN (1,3,7)','SELECT * FROM light WHERE k=2',
       'SELECT k FROM light WHERE k=3','SELECT count(*) FROM light WHERE k=2',
       'SELECT * FROM light WHERE k IS NULL','SELECT * FROM light ORDER BY v LIMIT 10',
       'SELECT * FROM light WHERE k=1 ORDER BY v','SELECT * FROM light WHERE k>2',
       'SELECT * FROM light WHERE k BETWEEN 3 AND 7','SELECT * FROM light WHERE v=2',
       'SELECT * FROM light WHERE k IN (2,4,8)','SELECT * FROM light WHERE k=4 OR k=8',
       'SELECT * FROM light WHERE rowid>3','SELECT k FROM light ORDER BY k DESC']
for mode in ['-list','-quote','-csv','-json']:
    for plan in plans:
        sql=ddl+'EXPLAIN QUERY PLAN '+plan+';'
        def run(exe):
            p=subprocess.run([exe,mode,'-header','-cmd','.explain off',':memory:',sql],capture_output=True,timeout=10)
            return p.returncode,p.stdout,p.stderr
        a,b=run(reference),run(candidate)
        if a!=b or a[0]!=0:
            failures.append(dict(case=mode,kind='plan',sql=sql,expected=excerpt(a),got=excerpt(b)))
        N+=1
report=dict(total=N,passed=N-len(failures),failed=len(failures),setups=images,failures=failures)
Path(sys.argv[3] if len(sys.argv)>3 else 'numeric-report.json').write_text(json.dumps(report,indent=2))
exact=sum(int(s['exact']) for s in images)
print(f"{report['passed']}/{N} numeric plan checks and {exact}/{len(images)} setup streams/images exact")
sys.exit(int(bool(failures) or exact!=len(images)))
