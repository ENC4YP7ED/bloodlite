#!/usr/bin/env python3
"""Check execution timing when ORDER BY is already supplied by an index."""
import json,subprocess,sys,tempfile
from pathlib import Path
BAD="abs(-9223372036854775808)"
SEED="""CREATE TABLE t(id INTEGER PRIMARY KEY,k INTEGER,name TEXT COLLATE NOCASE);
INSERT INTO t VALUES (1,9,'z'),(2,8,'green'),(3,7,'Green'),(4,9,'A'),(5,5,'B'),(6,3,'alpha'),(7,NULL,NULL),(8,9,'blue');
"""
def cases():
    for index,key in [('k','k'),('k DESC','k DESC'),('k','k DESC'),('k DESC','k'),
                      ('k','k,id'),('k','k DESC,id DESC'),('k DESC','k DESC,rowid'),
                      ('k,name DESC','k,name DESC'),('k,name DESC','k DESC,name'),
                      ('name','name'),('name','name DESC'),('k','k NULLS FIRST'),('k','k DESC NULLS LAST')]:
        for row in [4,6,7]:
            for limit in ['',' LIMIT 1',' LIMIT 6',' LIMIT 2 OFFSET 3']:
                for query in [f'SELECT id FROM t WHERE id!={row} OR {BAD}',
                              f'SELECT CASE id WHEN {row} THEN {BAD} ELSE id END AS n FROM t']:
                    yield index,query+' ORDER BY '+key+limit+';'
        yield index,'PRAGMA reverse_unordered_selects=ON; SELECT id,k FROM t ORDER BY '+key+' LIMIT 4;'
        yield index,'SELECT DISTINCT k FROM t ORDER BY '+key+' LIMIT 4;'
    for key in ['k DESC,id ASC','k ASC NULLS LAST','k DESC NULLS FIRST','k+1','id DESC','name COLLATE BINARY']:
        yield 'k','SELECT id FROM t ORDER BY '+key+' LIMIT 3;'
    for mode in ['json','csv','line','quote']:
        yield 'k',f".mode {mode}\n.headers on\nSELECT id,k FROM t WHERE id!=4 OR {BAD} ORDER BY k;"
def run(exe,path,sql):
    p=subprocess.run([exe,'test.db'],cwd=path,input=(sql+'\n').encode(),capture_output=True,timeout=10)
    return dict(status=p.returncode,out=p.stdout,err=p.stderr,files={f.name:f.read_bytes() for f in path.iterdir() if f.is_file()})
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    seeds={};reports=[]
    for index,sql in cases():
        if index not in seeds:
            with tempfile.TemporaryDirectory() as d:
                setup=run(a,Path(d),SEED+f'CREATE INDEX ix ON t({index});')
                assert not setup['status'] and not setup['err']
                seeds[index]=setup['files']['test.db']
        issues=[]
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            for d in [l,r]:(Path(d)/'test.db').write_bytes(seeds[index])
            for step,stmt in enumerate([sql,'PRAGMA integrity_check;SELECT id,k FROM t ORDER BY id;']):
                left,right=run(a,Path(l),stmt),run(b,Path(r),stmt)
                for k,v in left.items():
                    if v!=right[k]:
                        print(index,sql,step,k,repr(v)[:90],repr(right[k])[:90])
                        issues.append(dict(step=step,key=k,expected=repr(v)[:512],actual=repr(right[k])[:512]))
        reports.append(dict(index=index,sql=sql,issues=issues))
    hits=sum(not r['issues'] for r in reports)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(reports,indent=2)+'\n')
    print(f'{hits}/{len(reports)} exact index order and error timing cases')
    return int(hits!=len(reports))
if __name__=='__main__':raise SystemExit(main())
