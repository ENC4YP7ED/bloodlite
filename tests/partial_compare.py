#!/usr/bin/env python3
"""Compare already-delivered SQL rows, stderr and status on late failures."""
from pathlib import Path
import json,subprocess,sys
SEED = """create table t(id integer primary key,v integer);
insert into t values(1,11),(2,5),(3,7),(4,14),(5,0);
"""
def cases():
    nth = 'nth_value(v,id%3) OVER (ORDER BY id ROWS BETWEEN CURRENT ROW AND CURRENT ROW EXCLUDE NO OTHERS)'
    for mode in ['list','csv','json','column','table','box','line','quote']:
        for header in ['on','off']:
            yield f'{mode}-{header}', f'.mode {mode}\n.headers {header}\nSELECT {nth} AS n FROM t;'
    for projection in [nth, f'id,{nth}', f'{nth}+7', 'id,abs(case id when 3 then -9223372036854775808 else v end)', "id,json_extract(case id when 3 then 'bad' else '[11]' end,'$[0]')"]:
        for end in ['', ' LIMIT 2',' LIMIT 4',' LIMIT 4 OFFSET 1',' LIMIT 3 OFFSET 2',' ORDER BY id',' ORDER BY v DESC']:
            yield projection+end, f'SELECT {projection} FROM t{end};'
    yield 'resume',f'SELECT id,{nth} FROM t;\nSELECT 19;'
    yield 'subquery',f'SELECT id,(SELECT {nth} FROM t) FROM t;'
    yield 'insert',f'CREATE TABLE dst(n); INSERT INTO dst SELECT {nth} FROM t;\nSELECT count(*) FROM dst;'
    yield 'cte',f'WITH tmp AS (SELECT * FROM t) SELECT {nth} FROM tmp;'

def run(exe,sql):
    p=subprocess.run([exe,':memory:'],input=(SEED+sql+'\n').encode(),capture_output=True,timeout=10)
    return [p.returncode,p.stdout.hex(),p.stderr.hex()]

def main():
    a,b=[Path(p).resolve() for p in sys.argv[1:3]]
    report=[]
    for name,q in cases():
        x,y=run(a,q),run(b,q)
        report.append(dict(name=name,sql=q,expected=x,actual=y,match=x==y))
        if x!=y:print(name[:90],repr(bytes.fromhex(x[1]))[:100],repr(bytes.fromhex(y[1]))[:100],x[0],y[0])
    hits=sum(c['match'] for c in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{len(report)} exact prefix cases')
    return int(hits!=len(report))
if __name__=='__main__':raise SystemExit(main())
