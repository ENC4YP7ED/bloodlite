#!/usr/bin/env python3
"""Exercise index ties, ascending/descending covering scans and ordered predicates."""
from pathlib import Path
import tempfile,subprocess,sys,json
SCHEMA="""CREATE TABLE t(id INTEGER PRIMARY KEY, tenant INTEGER, score INTEGER, name TEXT, note TEXT);
INSERT INTO t VALUES (1,1,7,'alpha','a'), (2,1,7,'ALPHA','b'), (3,1,8,'beta','c'),
 (4,1,8,'BETA','d'),(5,1,8,'beta','e'),(6,1,NULL,'a','f'),(7,1,NULL,'A','g'),
 (8,2,7,'ALPHA','h'), (9,2,8,'beta','i'),(10,NULL,7,'BETA','j'),(11,NULL,7,'beta','k'),
 (12,NULL,NULL,NULL,'l'),(13,1,9,NULL,'m'),(14,1,9,NULL,'n'),(15,1,0,'alpha','o');
"""
BAD='abs(-9223372036854775808)'
def cases():
    for key in ['tenant,score','tenant DESC,score','tenant,score DESC','tenant DESC,score DESC']:
        for cond in ['tenant=1','tenant IS 1','1=tenant','tenant IS NULL','tenant=1 AND score>=7']:
            for order in ['score','score DESC','score DESC NULLS FIRST','score NULLS LAST',
                          'tenant,score DESC','tenant DESC,score','score DESC,id','score DESC,id DESC']:
                yield 'prefix',key,f"SELECT id,score FROM t WHERE {cond} ORDER BY {order} LIMIT 4 OFFSET 1;"
    for key in ['tenant,score,name','tenant,score DESC,name DESC','tenant DESC,score,name DESC']:
        for cond in ['tenant=1','tenant=1 AND score=8','tenant=1 AND score IS NULL']:
            for order in ['score DESC','score,name','score DESC,name DESC','name DESC','name','score DESC,name']:
                yield 'multi',key,f"SELECT id,score,name FROM t WHERE {cond} ORDER BY {order} LIMIT 6;"
    for key in ['name COLLATE NOCASE','name COLLATE NOCASE DESC','tenant,name COLLATE NOCASE']:
        cond='WHERE tenant=1' if key.startswith('tenant') else ''
        for term in ['name','name AS n','name COLLATE NOCASE AS n']:
            column='n' if ' AS ' in term else 'name'
            for order in ['COLLATE NOCASE','COLLATE NOCASE DESC','COLLATE BINARY','COLLATE BINARY DESC']:
                yield 'collate',key,f"SELECT id,{term} FROM t {cond} ORDER BY {column} {order} LIMIT 14;"
    for key in ['tenant,score','tenant,score DESC']:
        for cond in ['tenant IN (1,2)','tenant IS TRUE','tenant=1 OR tenant=2','tenant=score','tenant IN (1)','tenant<=2']:
            for order in ['score DESC','score','tenant DESC,score','tenant DESC,score DESC']:
                yield 'bounds',key,f"SELECT id,tenant,score FROM t WHERE {cond} ORDER BY {order} LIMIT 12;"
    for key in ['tenant,score','tenant,score DESC','score','score DESC']:
        cond='tenant=1 AND ' if key.startswith('tenant') else ''
        for order in ['score','score DESC','score DESC NULLS FIRST','score NULLS LAST']:
            for tail in [' LIMIT 1',' LIMIT 10',' LIMIT 1 OFFSET 3']:
                yield 'fault',key,f"SELECT id,score FROM t WHERE {cond}(id!=3 OR {BAD}) ORDER BY {order}{tail};"
                yield 'skip',key,f"SELECT CASE id WHEN 13 THEN {BAD} ELSE id END FROM t WHERE {cond}1 ORDER BY {order}{tail};"
    for key in ['tenant,score','tenant,score DESC']:
        for clause in ['tenant=1','tenant=1 AND score IS NOT NULL','tenant IS NULL']:
            for order in ['score','score DESC','score DESC,id DESC','score,id DESC']:
                yield 'plan',key,f"EXPLAIN QUERY PLAN SELECT id,score FROM t WHERE {clause} ORDER BY {order} LIMIT 1;"

def invoke(exe,d,sql):
    r=subprocess.run([exe,'test.db'],cwd=d,input=(sql+'\n').encode(),capture_output=True,timeout=12)
    return dict(status=r.returncode,out=r.stdout,err=r.stderr,files={f.name:f.read_bytes() for f in d.iterdir() if f.is_file()})
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    analyze='ANALYZE;' if '--analyze' in sys.argv[3:] else ''
    seeds={};report=[];count={}
    for group,key,sql in cases():
        if key not in seeds:
            with tempfile.TemporaryDirectory() as d:
                ref=invoke(a,Path(d),SCHEMA+f'CREATE INDEX ix ON t({key});{analyze}')
                assert not ref['status'] and not ref['err']
                seeds[key]=ref['files']['test.db']
        mismatches=[]
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            for d in [l,r]:(Path(d)/'test.db').write_bytes(seeds[key])
            for step,q in enumerate([sql,'PRAGMA integrity_check;SELECT id,score,name FROM t ORDER BY id;']):
                left,right=invoke(a,Path(l),q),invoke(b,Path(r),q)
                for k,v in left.items():
                    if v!=right[k]:
                        print(group,key,sql,step,k,repr(v)[:110],repr(right[k])[:110])
                        mismatches.append(dict(step=step,key=k,expected=repr(v)[:512],actual=repr(right[k])[:512]))
        report.append(dict(group=group,index=key,sql=sql,issues=mismatches))
        hits,n=count.get(group,(0,0));count[group]=(hits+int(not mismatches),n+1)
    if len(sys.argv)>3 and sys.argv[3]!='--analyze':Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    hits=sum(not r['issues'] for r in report)
    print(count)
    print(f'{hits}/{len(report)} exact index ties and planner cases')
    return int(hits!=len(report))
if __name__=='__main__':raise SystemExit(main())
