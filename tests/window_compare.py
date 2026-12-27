#!/usr/bin/env python3
"""Compare window SQL using literal stdout, stderr and process exit codes."""
import argparse, json, subprocess
from pathlib import Path
SETUP = """CREATE TABLE t(id INTEGER PRIMARY KEY,p TEXT,x,v INT);
INSERT INTO t VALUES (1,'a',NULL,11),(2,'a',1,5),(3,'a',1,7),(4,'a',2,14),(5,'a',5,NULL),(6,'a',NULL,9),(7,'b',2,10),(8,'b',3,20),(9,'b',3,30),(10,'b',9,40),(11,'a','red',19),(12,'a','red',13),(13,'b',x'61',15);
CREATE TABLE wide(x INTEGER); INSERT INTO wide VALUES(9007199254740991),(9007199254740992),(9007199254740993),(9007199254740994),(9007199254740996);
CREATE TABLE empty(x INTEGER);
"""

def cases():
    for unit in ('ROWS','GROUPS','RANGE'):
        for order in ['x','x DESC','x NULLS LAST','x DESC NULLS FIRST']:
            for frame in ['1 PRECEDING AND CURRENT ROW','CURRENT ROW AND 1 FOLLOWING','2 PRECEDING AND 1 PRECEDING','1 FOLLOWING AND 3 FOLLOWING','UNBOUNDED PRECEDING AND 1 PRECEDING','1 FOLLOWING AND UNBOUNDED FOLLOWING','UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING','2 PRECEDING AND 1 FOLLOWING']:
                for omit in ['',' EXCLUDE CURRENT ROW',' EXCLUDE GROUP',' EXCLUDE TIES',' EXCLUDE NO OTHERS']:
                    clause=f'PARTITION BY p ORDER BY {order} {unit} BETWEEN {frame}{omit}'
                    yield 'frames',f'SELECT id,count(*) OVER w,group_concat(id) OVER w,sum(v) FILTER (WHERE v%2) OVER w,first_value(id) OVER w,last_value(id) OVER w,nth_value(id,2) OVER w FROM t WINDOW w AS ({clause}) ORDER BY id;'
    for unit in ('ROWS','GROUPS','RANGE'):
        for off in ['-1','1.5',"'3'",'1.0','NULL',"'no'",'x','(x+1)','(SELECT 1)','abs(-1)','1+2','CAST(1 AS REAL)','9223372036854775808']:
            for endpoint in [f'{off} PRECEDING AND CURRENT ROW',f'CURRENT ROW AND {off} FOLLOWING']:
                yield 'offsets',f'SELECT sum(v) OVER (ORDER BY x {unit} BETWEEN {endpoint}) FROM t;'
        for fn in ['row_number()','rank()','lead(x)','lag(x)','ntile(2)','percent_rank()','cume_dist()','first_value(x)','last_value(x)','nth_value(x,1)','sum(x)','count(*)']:
            yield 'ignored-frame',f'SELECT {fn} OVER (ORDER BY x {unit} -1 PRECEDING) FROM t;'
        for tail in ['FROM empty','FROM t LIMIT 0','FROM t WHERE 0']:
            yield 'empty',f'SELECT sum(x) OVER (ORDER BY x {unit} -1 PRECEDING) {tail};'
    for order in ['x','x DESC']:
        for off in ['0','1','2','0.5','2.0']:
            yield 'wide',f"SELECT x,group_concat(x) OVER (ORDER BY {order} RANGE BETWEEN {off} PRECEDING AND {off} FOLLOWING) FROM wide ORDER BY x;"
    for sql in [
        "SELECT id, row_number() FILTER(WHERE v) OVER (ORDER BY x) FROM t;",
        "SELECT id, rank() FILTER(WHERE 1) OVER () FROM t;",
        "SELECT id, abs(x) OVER () FROM t;",
        "SELECT id, count(DISTINCT p) OVER () FROM t;",
        "SELECT id, sum(x ORDER BY id) OVER () FROM t;",
        "SELECT id, row_number() OVER (w PARTITION BY x) FROM t WINDOW w AS (ORDER BY v);",
        "SELECT id, row_number() OVER (w ORDER BY id) FROM t WINDOW w AS (ORDER BY v);",
        "SELECT id, row_number() OVER (w) FROM t WINDOW w AS (ROWS CURRENT ROW);",
        "SELECT id, row_number() OVER no_such FROM t;",
        "SELECT id, row_number() OVER (ORDER BY x) AS n FROM t WHERE n<3;",
        "SELECT id FROM t WHERE rank() OVER (ORDER BY x)=1;",
        "SELECT id, sum(v) OVER (ORDER BY row_number() OVER (ORDER BY x)) FROM t;",
        "SELECT row_number() FROM t;",
        "SELECT id, nth_value(x,0) OVER (ORDER BY x) FROM t;",
        "SELECT id, lag(x,1.0,99) OVER (ORDER BY id) FROM t;",
        "SELECT id, group_concat(x) FILTER(WHERE x IS NOT NULL) OVER (PARTITION BY p) FROM t;",
        "SELECT p, sum(sum(v)) FILTER(WHERE count(*)>3) OVER (ORDER BY p) FROM t GROUP BY p;",
        "SELECT id, sum(v) FILTER(WHERE v>(SELECT avg(v) FROM t)) OVER (ORDER BY id) FROM t;",
        "SELECT id, sum((SELECT id)) OVER (PARTITION BY p ORDER BY id) FROM t;",
        "SELECT id, sum(v) OVER (ORDER BY (SELECT id)) FROM t ORDER BY id;",
        "SELECT id, (SELECT count(*) OVER () FROM t AS u WHERE u.p=t.p) FROM t;",
        "SELECT * FROM (SELECT id, row_number() OVER (PARTITION BY p ORDER BY x) n FROM t) WHERE n<=2 ORDER BY id;",
        "SELECT id, row_number() OVER w, lag(v) OVER w, rank() OVER w FROM t WINDOW w AS (PARTITION BY p ORDER BY x NULLS LAST);",
        "SELECT id, sum(v) OVER (w ROWS 1 PRECEDING) FROM t WINDOW w AS (PARTITION BY p ORDER BY x);",
        "SELECT id, sum(v) OVER w2 FROM t WINDOW w AS (PARTITION BY p),w2 AS (w ORDER BY id);",
        "SELECT sum(v) OVER (ORDER BY x RANGE 1.0 PRECEDING) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x RANGE BETWEEN -1 PRECEDING AND 1 FOLLOWING) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x,v RANGE 1 PRECEDING) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x GROUPS BETWEEN CURRENT ROW AND 1 PRECEDING) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x ROWS BETWEEN 1 FOLLOWING AND CURRENT ROW) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x ROWS UNBOUNDED FOLLOWING) FROM t;",
        "SELECT sum(v) OVER (ORDER BY x GROUPS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED PRECEDING) FROM t;",
        "SELECT id, count(*) OVER (GROUPS CURRENT ROW EXCLUDE TIES) FROM t;",
        "SELECT id, count(*) OVER (ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING EXCLUDE GROUP) FROM t;",
        "SELECT id, group_concat(id) OVER (ORDER BY p COLLATE NOCASE GROUPS CURRENT ROW EXCLUDE CURRENT ROW) FROM t;",
    ]:
        yield 'syntax',sql

    # Expressions that parse like constants can still be runtime-invalid
    # offsets. Rank and navigation functions use their own fixed frames.
    for off in ['unknown','missing.x','unknown(1)','round(1)','1/0','-0.0','+1','1 IS NOT NULL','(SELECT bad)','(SELECT 1 FROM missing)','CASE WHEN 1 THEN 1 ELSE 2 END']:
        for fn in ['sum(v)','rank()']:
            yield 'offset-extra',f'SELECT {fn} OVER (ORDER BY x ROWS {off} PRECEDING) FROM t;'
    for order in ['x', 'x DESC']:
        for off in ['1.0','0.5','2.0','0','1','2']:
            for fr in [f'{off} PRECEDING AND CURRENT ROW',f'CURRENT ROW AND {off} FOLLOWING',f'{off} PRECEDING AND {off} PRECEDING',f'{off} FOLLOWING AND {off} FOLLOWING']:
                yield 'wide-extra',f'SELECT rowid,group_concat(rowid) OVER(ORDER BY {order} RANGE BETWEEN {fr}) FROM wide ORDER BY x;'
    for expr in ['sum(x)','count(*)','nth_value(v,2)','lag(v,-1)','lead(v,1,77)','row_number()','rank()','dense_rank()','percent_rank()','cume_dist()','ntile(4)']:
        yield 'peers',f'SELECT id,{expr} OVER (PARTITION BY p ORDER BY x DESC NULLS FIRST GROUPS BETWEEN 1 PRECEDING AND 2 FOLLOWING EXCLUDE TIES) FROM t ORDER BY id;'
    for text in [
        'SELECT rank(1) FROM t;', 'SELECT RANK() FROM t;',
        'SELECT id, row_number() over () as X FROM t WHERE x<3;',
        'SELECT row_number() OVER () n FROM t GROUP BY n;',
        'SELECT sum(v) OVER () AS rn FROM t WHERE RN<3;',
        'SELECT row_number() OVER () n FROM t GROUP BY 1;',
        'SELECT sum(x) FROM t WHERE Row_Number() OVER ()<3;',
        'SELECT rank() OVER(ORDER BY count(*)) FROM t;',
        'SELECT row_number() OVER () FROM t ORDER BY rank() OVER (ORDER BY v);',
        'SELECT lag(x) FILTER(WHERE 1) FROM t;',
        'SELECT ltrim(x) FILTER (WHERE v) OVER () FROM t;',
        'SELECT sum(v) OVER (w ORDER BY id) FROM t WINDOW w AS (ORDER BY x ROWS CURRENT ROW);',
        'SELECT rank() OVER () r FROM t ORDER BY r;',
        'SELECT sum(x) OVER () s FROM t HAVING s;',
        'SELECT rank() OVER () n FROM t GROUP BY x HAVING n;',
        'SELECT id FROM t LIMIT rank() OVER ();',
        'SELECT id, (SELECT count(*) OVER(ORDER BY u.id) FROM t u WHERE u.p=t.p ORDER BY u.id DESC LIMIT 1) FROM t;',
        'SELECT sum(v) OVER (ORDER BY x RANGE 1 PRECEDING) FROM t LIMIT 0;',
        'SELECT row_number() OVER (RANGE 2 PRECEDING) FROM t;',
        'SELECT sum(x) OVER (ORDER BY id) FROM t GROUP BY row_number() OVER ();',
        'SELECT count(*) FROM t HAVING rank() OVER ()=1;',
        'SELECT lag(x) FROM t;', 'SELECT NoSuch(x) OVER () FROM t;',
        'SELECT min(x,id) OVER () FROM t;', 'SELECT sum(rank() OVER()) FROM t;',
        'SELECT sum(v) OVER(ORDER BY x) AS n FROM t WHERE n>1;',
        'SELECT row_number() OVER () n FROM t WHERE n=1;',
        'SELECT sum(v) FILTER(WHERE v>10) OVER (w ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) FROM t WINDOW w AS (PARTITION BY p ORDER BY x);',
        "SELECT id, group_concat(id) OVER (PARTITION BY p ORDER BY x ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM t WHERE p='a' ORDER BY id;",
        'SELECT sum(v) OVER (ORDER BY x) AS r,lag(x) OVER (ORDER BY x DESC) FROM t ORDER BY id;',
    ]:
        yield 'syntax-extra',text

def extended():
    # Separate probes include a mid-result fault, so preceding output bytes
    # are part of the comparison as well as the final error message.
    for sql in ["SELECT id, sum(v) OVER (ORDER BY x ROWS 1 PRECEDING) FROM t ORDER BY rank() OVER (ORDER BY id);",
       "SELECT row_number() OVER(ORDER BY id) AS r,lag(id,1) OVER (ORDER BY id) AS prev FROM t WHERE id>5;",
       "SELECT coalesce(lag(id) OVER (ORDER BY x),0) FROM t;",
       "SELECT sum(v) OVER(ORDER BY x GROUPS BETWEEN 3 FOLLOWING AND 2 FOLLOWING) FROM t;",
       "SELECT sum(v) OVER(ORDER BY x RANGE BETWEEN 1 PRECEDING AND 2 PRECEDING) FROM t;",
       "SELECT sum(v) OVER(PARTITION BY p ORDER BY x GROUPS BETWEEN CURRENT ROW AND CURRENT ROW EXCLUDE NO OTHERS) FROM t;",
       "SELECT nth_value(v,0) OVER (ORDER BY id ROWS BETWEEN CURRENT ROW AND CURRENT ROW EXCLUDE CURRENT ROW) FROM t;",
       "SELECT nth_value(v,0) OVER (ORDER BY id ROWS BETWEEN 8 PRECEDING AND 7 PRECEDING) FROM t;",
       "SELECT nth_value(v,id%3) OVER (ORDER BY id ROWS BETWEEN CURRENT ROW AND CURRENT ROW EXCLUDE NO OTHERS) FROM t;",
       "SELECT lag(v,1.5,999) OVER (ORDER BY id) FROM t;",
       "SELECT lead(v,'-1',999) OVER (ORDER BY id) FROM t;",
       "SELECT ntile(1.7) OVER (ORDER BY id) FROM t;",
       "SELECT ntile(0) OVER (ORDER BY id) FROM t;",
       "SELECT sum(v) OVER (ORDER BY x ROWS random() PRECEDING) FROM t;",
       "SELECT sum(v) OVER (ORDER BY x ROWS BETWEEN abs(x) PRECEDING AND CURRENT ROW) FROM t;",
       "SELECT first_value(v) OVER (ORDER BY x ROWS 1.1 PRECEDING) FROM t;",
       "SELECT group_concat(id) OVER (ORDER BY x COLLATE NOCASE ROWS 1 PRECEDING) FROM t;",
       "SELECT id, row_number() OVER (ORDER BY id ROWS BETWEEN 2 PRECEDING AND 1 FOLLOWING EXCLUDE NO OTHERS) FROM t;",
       "SELECT row_number() OVER (w PARTITION BY p) FROM t WINDOW w AS ();",
       "SELECT row_number() OVER w FROM t WINDOW w AS (x ORDER BY v),x AS (PARTITION BY p);",
       "SELECT sum(v) OVER w FROM t WINDOW w AS (x ORDER BY v),x AS (PARTITION BY p);",
       "SELECT sum(v) OVER (RANGE CURRENT ROW EXCLUDE GROUP) FROM t;",
       "SELECT id, sum(v) FILTER (WHERE v) OVER (PARTITION BY p ORDER BY id ROWS BETWEEN (1+1) PRECEDING AND (2-1) FOLLOWING) FROM t;",
       "SELECT id, (SELECT avg(u.v) OVER () FROM t u WHERE u.id<=t.id) FROM t;",
       "SELECT (SELECT row_number() OVER (ORDER BY id) FROM t LIMIT 1) FROM t;",
       "SELECT id,count(*) OVER win FROM t WINDOW win AS (ORDER BY id) ORDER BY count(*) OVER win;",
       "SELECT id FROM t GROUP BY id HAVING row_number() OVER()=1;",
       "SELECT group_concat(rowid) OVER(ORDER BY x ROWS BETWEEN 3 PRECEDING AND CURRENT ROW EXCLUDE GROUP) FROM wide;",
       "SELECT max(x, rank() OVER ()) FROM t;",
       "SELECT sum(max(x)) OVER () FROM t GROUP BY p;",
       "SELECT count(*) OVER (ORDER BY id ROWS BETWEEN -2 PRECEDING AND -1 PRECEDING EXCLUDE CURRENT ROW) FROM t ORDER BY x;"]:
        yield 'extended',sql

def run(exe,sql):
    p=subprocess.run([exe,':memory:'],input=(SETUP+sql+'\n').encode(),capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle',type=Path)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('report',type=Path,nargs='?')
    parser.add_argument('--extra',action='store_true',help='run the separate mid-result and chaining probes')
    args=parser.parse_args()
    a,b=args.oracle.resolve(),args.candidate.resolve()
    report=[]
    suite=extended if args.extra else cases
    for group,sql in suite():
        x,y=run(a,sql),run(b,sql)
        item={'group':group,'sql':sql,'match':x==y}
        if x!=y:
            print(group,sql,repr(x)[:260],repr(y)[:260],sep='\n',flush=True)
            item.update(expected=[x[0],x[1].hex(),x[2].hex()],actual=[y[0],y[1].hex(),y[2].hex()])
        report.append(item)
    hits=sum(c['match'] for c in report)
    if args.report:args.report.write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{len(report)} exact window queries')
    return int(hits!=len(report))
if __name__=='__main__':raise SystemExit(main())
