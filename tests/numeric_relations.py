"""Exact numeric EXPLAIN QUERY PLAN checks for grouping and two-table joins.
Run with python3 numeric_relations.py /path/to/sqlite3 /path/to/bloodlite [report.json]
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
ref,sub=[Path(p).resolve() for p in sys.argv[1:3]]

sql="""CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);"""
left="""CREATE TABLE a(id INTEGER PRIMARY KEY, k INTEGER, title TEXT, n INTEGER);INSERT INTO a VALUES (1,1,'X',9),(2,2,'X',8),(3,1,'Z',5),(4,2,'Y',3),(5,3,'Z',2);"""
right="""CREATE TABLE b(id INTEGER PRIMARY KEY, k INTEGER, title TEXT, quantity INTEGER);INSERT INTO b VALUES (1,1,'X',11),(2,2,'X',12),(3,1,'Z',15),(4,2,'Y',13),(5,3,'Z',14);"""

def tables(i):
    return left+right+('CREATE INDEX ak ON a(k);' if i&1 else '')+('CREATE INDEX bk ON b(k);' if i&2 else '')

def pair_queries():
    for q in ['a.id FROM a JOIN b ON a.k=b.k WHERE a.k=2',
              'a.id FROM a JOIN b ON a.k=b.k WHERE b.k=2',
              'a.id FROM a JOIN b ON a.k=b.k WHERE b.k=1',
              'a.id FROM a JOIN b ON a.k=b.k WHERE a.id>=2',
              'a.id FROM a JOIN b ON a.k=b.k WHERE a.id<5',
              'a.id FROM a JOIN b USING(k) ORDER BY a.k',
              'a.id FROM a JOIN b USING(k) ORDER BY b.quantity',
              '* FROM a JOIN b USING(k) ORDER BY a.id',
              'a.id FROM a JOIN b USING(k) WHERE a.id=1',
              'a.id FROM a JOIN b ON a.id=b.k WHERE b.id=2',
              'a.id FROM a JOIN b USING(k) WHERE a.k=1',
              'a.id FROM a JOIN b ON a.k=b.k WHERE a.title=2',
              'a.id FROM a JOIN b USING(k) LIMIT 2 OFFSET 3',
              'a.id FROM a JOIN b USING(k) ORDER BY a.id LIMIT 2',
              'a.id FROM a JOIN b ON a.k=b.k WHERE a.id BETWEEN 1 AND 4',
              'a.id FROM a JOIN b USING(k)','a.id,b.id FROM a JOIN b ON a.k=b.k',
              '* FROM a JOIN b USING(k)','a.title,b.quantity FROM a LEFT JOIN b ON a.k=b.k',
              'a.k FROM a,b WHERE b.k=a.k','a.id FROM a JOIN b ON a.id=b.k',
              'a.id FROM a JOIN b ON a.k=b.id','a.id FROM a CROSS JOIN b',
              'a.id FROM a JOIN b ON a.id=b.id','count(*) FROM a JOIN b USING(k)',
              'a.title FROM a JOIN b USING(k)','b.quantity FROM a JOIN b USING(k)',
              'a.k,count(*) FROM a JOIN b USING(k) GROUP BY a.k',
              'a.k,count(*) FROM a LEFT JOIN b USING(k) GROUP BY a.k',
              'a.k,count(b.quantity) FROM a JOIN b USING(k) GROUP BY a.k',
              'a.id FROM a LEFT JOIN b USING(k) WHERE a.id=1']:
        yield 'SELECT '+q

def group_queries():
    for q in ['k,count(DISTINCT title) FROM a GROUP BY k ORDER BY 2',
              'k,count(DISTINCT title) FROM a GROUP BY k ORDER BY k',
              'k,count(DISTINCT k) FROM a GROUP BY k',
              'k,count(*) FROM a WHERE k IN (1,2,3) GROUP BY k',
              'k,MIN(n),MAX(n) FROM a GROUP BY k',
              'k,count(DISTINCT title) FROM a GROUP BY k',
              'k,count(*) FROM a WHERE k BETWEEN 1 AND 3 GROUP BY k',
              'k,count(*) FROM a WHERE k IN (1,3) GROUP BY k',
              'k,title,count(*) FROM a GROUP BY k,title ORDER BY 3',
              'title,count(*) FROM a WHERE k=1 GROUP BY title ORDER BY 2',
              'k,count(*) FROM a WHERE k=1 GROUP BY k ORDER BY 2',
              'k,count(*) FROM a GROUP BY k','k,sum(n) FROM a GROUP BY k','k FROM a GROUP BY k',
              'k,count(*) FROM a GROUP BY k ORDER BY k','k,count(*) FROM a GROUP BY k ORDER BY k DESC',
              'k,count(*) FROM a GROUP BY k HAVING count(*)>2',
              'k,count(*) FROM a GROUP BY k ORDER BY count(*)',
              'k,count(*) FROM a GROUP BY k ORDER BY count(*) DESC LIMIT 1',
              'k,count(*) FROM a WHERE k=1 GROUP BY k','k,count(*) FROM a WHERE k>=1 GROUP BY k',
              'title,count(*) FROM a GROUP BY title','k,title,count(*) FROM a GROUP BY k,title',
              'id,count(*) FROM a GROUP BY id','k,count(*),sum(n) FROM a GROUP BY k ORDER BY 2',
              'k,sum(n) FROM a GROUP BY k ORDER BY sum(n)','count(*) FROM a GROUP BY k ORDER BY count(*)',
              'k,count(*) FROM a GROUP BY k HAVING count(*)>1 ORDER BY 2',
              'k,count(*) FROM a GROUP BY k ORDER BY count(*) DESC,k',
              'k,count(*) FROM a WHERE k>=1 GROUP BY k ORDER BY 2',
              'k,count(*) FROM a WHERE n>0 GROUP BY k ORDER BY 2',
              'title,count(*) FROM a WHERE k=1 GROUP BY title','k,count(*) FROM a GROUP BY k LIMIT 1',
              'k,count(*) FROM a GROUP BY k ORDER BY k LIMIT 2 OFFSET 3',
              'title,count(*) FROM a GROUP BY title ORDER BY title DESC',
              'k,count(*) FROM a WHERE 0 GROUP BY k']:
        yield 'SELECT '+q

def setups():
    for suffix in ['', 'ANALYZE;']:
        yield sql+suffix,['SELECT t.k FROM t JOIN t AS t2 USING(label)',
            'SELECT t.k FROM t LEFT JOIN t AS t2 ON t.label=t2.label',
            'SELECT label,count(*) FROM t GROUP BY label',
            'SELECT label,count(*) FROM t GROUP BY label ORDER BY label',
            'SELECT label,count(*) FROM t GROUP BY label HAVING count(*)>1',
            'SELECT label,count(*) FROM t GROUP BY label ORDER BY count(*)']
        for i in range(4):
            yield tables(i)+suffix,list(group_queries())+list(pair_queries())

def run(exe,path,sql,read):
    args=['-readonly'] if read else []
    p=subprocess.run([exe,*args,path],input=(sql+'\n').encode(),capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr

def excerpt(r):
    return [r[0],*(s.decode('utf-8','replace') for s in r[1:])]

def check(q):
    text='.explain off\nEXPLAIN QUERY PLAN '+q+';'
    a=run(ref,x,text,True)
    b=run(sub,y,text,True)
    if a==b and a[0]==0:return None
    return dict(case=label,sql=q,expected=excerpt(a),got=excerpt(b))

def digest(path):
    return sha256(path.read_bytes()).hexdigest() if path.exists() else None

failures=[]
images=[]
N=0
with TemporaryDirectory() as tmp:
    for label,(ddl,queries) in enumerate(setups()):
        x=Path(tmp)/f'oracle{label}.db'
        y=Path(tmp)/f'blood{label}.db'
        a=run(ref,x,ddl,False)
        b=run(sub,y,ddl,False)
        r=dict(case=label,reference=digest(x),candidate=digest(y),streams=a==b and a[0]==0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            failures.extend(item for item in pool.map(check,queries) if item)
        N+=len(queries)
        r['exact']=r['streams'] and r['reference']==r['candidate']==digest(x)==digest(y) and bool(r['reference'])
        images.append(r)
report=dict(total=N,passed=N-len(failures),failed=len(failures),setups=images,failures=failures)
Path(sys.argv[3] if len(sys.argv)>3 else 'numeric-relations.json').write_text(json.dumps(report,indent=2))
exact=sum(int(s['exact']) for s in images)
print(f"{report['passed']}/{N} numeric plans and {exact}/{len(images)} setup streams/images exact")
sys.exit(int(bool(failures) or exact!=len(images)))
