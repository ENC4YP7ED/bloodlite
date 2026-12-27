#!/usr/bin/env python3
"""Raw differential tests for interrupted filters, compound queries and limits."""
from pathlib import Path
import json,subprocess,sys,tempfile
SEED = "CREATE TABLE t(id INTEGER PRIMARY KEY,v INTEGER); INSERT INTO t VALUES(1,44),(2,33),(3,22),(4,11),(5,55);"
CHECK = "SELECT * FROM t ORDER BY id; PRAGMA integrity_check;"
BAD = 'abs(-9223372036854775808)'
FAULT = f'CASE id WHEN 3 THEN {BAD} ELSE v END'
WHERE = f'CASE id WHEN 3 THEN {BAD} ELSE id END>0'
def cases():
    for clause in [WHERE, f'id!=3 OR {BAD}', f'id>1 AND {WHERE}', "json_extract(CASE id WHEN 3 THEN 'bad' ELSE '[1]' END,'$[0]')"]:
        for end in ['', ' LIMIT 0',' LIMIT 2',' LIMIT 3',' LIMIT 2 OFFSET 1',' LIMIT 2 OFFSET 2',' ORDER BY id',' ORDER BY id DESC',' ORDER BY v',' ORDER BY v LIMIT 1']:
            yield 'where', f'SELECT id,v FROM t WHERE {clause}{end};'
    for order in ["1","n","1 DESC","n DESC"]:
        for end in ["", " LIMIT 1", " LIMIT 1 OFFSET 2"]:
            for base in [f'SELECT 2 AS n UNION ALL SELECT id FROM t WHERE {WHERE}',f'SELECT id AS n FROM t WHERE {WHERE} UNION ALL SELECT 2']:
                yield "merge",f"{base} ORDER BY {order}{end};"
    for mode in ['list','json','csv','column','box','line','quote']:
        for query in [f'SELECT id AS n FROM t WHERE {WHERE};',f'SELECT 42 AS n UNION ALL SELECT {FAULT} FROM t;']:
            yield 'mode', f'.mode {mode}\n.headers on\n{query}'
    for base in [f'SELECT 5 AS n UNION ALL SELECT {BAD}',
                 f'SELECT 5 AS n UNION ALL SELECT {FAULT} FROM t',
                 f'SELECT 5 AS n UNION ALL SELECT id FROM t WHERE {WHERE}',
                 f'SELECT {FAULT} FROM t UNION ALL SELECT 99',
                 f'SELECT id FROM t WHERE {WHERE} UNION ALL SELECT 99',
                 f'SELECT 7 UNION ALL SELECT 9 UNION ALL SELECT {FAULT} FROM t UNION ALL SELECT 8']:
        for tail in ['', ' LIMIT 0',' LIMIT 1',' LIMIT 3',' LIMIT 5 OFFSET 1',' LIMIT 5 OFFSET 2',' LIMIT 1 OFFSET 3',' ORDER BY 1',' ORDER BY 1 LIMIT 1']:
            yield 'union-all',base+tail+';'
    for op in ('UNION','INTERSECT','EXCEPT'):
        for base in (f'SELECT 5 {op} SELECT {FAULT} FROM t',f'SELECT {FAULT} FROM t {op} SELECT 5',f'SELECT 5 UNION ALL SELECT {FAULT} FROM t {op} SELECT 7',f'SELECT 5 {op} SELECT 7 UNION ALL SELECT {FAULT} FROM t'):
            yield 'set', base+';'
    for sql in [
        f'SELECT 5 UNION ALL SELECT {BAD} UNION ALL SELECT missing;',
        f'SELECT 5 UNION ALL SELECT {BAD} UNION ALL SELECT 1,2;',
        f'SELECT 5 UNION ALL SELECT {BAD} LIMIT 1;',
        f'SELECT (SELECT 1 UNION ALL SELECT {BAD});',
        f'SELECT (SELECT id FROM t WHERE {WHERE});',
        f'SELECT count(*) FROM t WHERE {WHERE};',
        f'SELECT sum(v) FROM t WHERE {WHERE} GROUP BY v;',
        f'SELECT id FROM t WHERE {WHERE};\nSELECT 19;',
        f"SELECT DISTINCT v%2 FROM t WHERE {WHERE};",
        f'SELECT id FROM t WHERE id=2 OR {WHERE};',
        f'SELECT {FAULT} FROM t LIMIT 1 OFFSET 3;',
        f'SELECT {FAULT} FROM t ORDER BY id LIMIT 1 OFFSET 3;',
        f'SELECT id FROM t WHERE {WHERE} UNION ALL VALUES (3),(4);',
        f'WITH tmp AS (SELECT * FROM t) SELECT id FROM tmp WHERE {WHERE};',
        f'CREATE TABLE dst(n); INSERT INTO dst SELECT 1 UNION ALL SELECT {BAD};\nSELECT count(*) FROM dst;',
        f'CREATE TABLE dst(n); INSERT INTO dst SELECT id FROM t WHERE {WHERE};\nSELECT count(*) FROM dst;',
        f'VALUES(1),(2),({BAD}),(4);',
        f'VALUES(1),(2) UNION ALL SELECT {BAD};',
    ]:yield 'other',sql

def cli(exe,root,sql):
    p=subprocess.run([exe,'test.db'],cwd=root,input=(sql+'\n').encode(),capture_output=True,timeout=12)
    return dict(exit=p.returncode,out=p.stdout,err=p.stderr,files={p.name:p.read_bytes() for p in root.iterdir() if p.is_file()})
def main():
    a,b=[Path(x).resolve() for x in sys.argv[1:3]]
    report=[]
    for group,sql in cases():
        item={'group':group,'sql':sql,'differences':[]}
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            for j,text in enumerate((SEED,sql,CHECK)):
                x,y=cli(a,Path(left),text),cli(b,Path(right),text)
                for k in x:
                    if x[k]!=y[k]:
                        print(group,j,k,sql,repr(x[k])[:120],repr(y[k])[:120],sep=' | ',flush=True)
                        item['differences'].append(dict(step=j,key=k,expected=repr(x[k])[:512],actual=repr(y[k])[:512]))
        report.append(item)
    hits=sum(not c['differences'] for c in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{len(report)} exact WHERE and compound cases')
    return int(hits!=len(report))
if __name__=='__main__':raise SystemExit(main())
