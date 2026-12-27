"""Differential checks for sqlite_stat1 refresh, sampling and schema changes."""
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha256
import json
import subprocess
import sys

ref,sub=[Path(p).resolve() for p in sys.argv[1:3]]

def rows(n,period):
    return 'INSERT INTO stock VALUES '+','.join(f"({i},{i%period},{i*7%29},'item{i}')" for i in range(1,n+1))+';'

schema="""CREATE TABLE stock(id INTEGER PRIMARY KEY, category INTEGER, quantity INTEGER, title TEXT);
CREATE INDEX cat ON stock(category);
CREATE INDEX cat_q ON stock(category,quantity DESC);
CREATE INDEX qty ON stock(quantity);
"""
stats='SELECT rowid,* FROM sqlite_stat1 ORDER BY rowid;'
read=stats+'PRAGMA integrity_check;'
check='EXPLAIN QUERY PLAN SELECT * FROM stock WHERE category=1 AND quantity=2;'
def scripts():
    for n,period in [(25,23),(120,3),(96,11),(110,110),(128,1)]:
        yield f"sample-{n}-{period}",[schema+rows(n,period)+'ANALYZE;'+stats]+[
            f'PRAGMA analysis_limit={limit};ANALYZE;'+stats for limit in [1,2,4,8,11,15,32,63,128,0]]
    yield 'reload',[schema+'ANALYZE sqlite_schema;', 'ANALYZE;', 'ANALYZE stock;', 'ANALYZE qty;',
                    rows(50,5)+'ANALYZE stock;'+stats, 'ANALYZE sqlite_master;', 'ANALYZE sqlite_stat1;',
                    "UPDATE sqlite_stat1 SET stat='8000 3000' WHERE idx='cat';ANALYZE main.sqlite_schema;"+stats+check,
                    'ANALYZE MAIN;'+stats, 'ANALYZE main.qty;'+stats,'ANALYZE main.stock;'+stats]
    yield 'drop',[schema+rows(25,4)+'ANALYZE;'+stats, 'DROP INDEX cat;'+stats, 'DROP INDEX cat_q;'+stats, 'DROP TABLE stock;'+stats]
    yield 'transaction',[schema+rows(42,4)+'ANALYZE;', 'BEGIN;DELETE FROM stock;ANALYZE;'+stats+'ROLLBACK;'+stats,
                         'BEGIN;DELETE FROM stock;ANALYZE stock;COMMIT;'+stats,'ANALYZE stock;']
    yield 'multiple',['CREATE TABLE small(u TEXT);INSERT INTO small VALUES (NULL),(\'x\');'+schema+rows(55,7)+'ANALYZE;'+stats,
                      'ANALYZE cat;'+stats, 'ANALYZE small;'+stats, 'ANALYZE main.stock;'+stats, 'ANALYZE nonexistent;']
    yield 'partial',[schema+rows(77,12)+'CREATE INDEX available ON stock(quantity) WHERE category>3;ANALYZE;'+stats,
                     'ANALYZE available;'+stats, 'DROP INDEX available;'+stats]
    yield 'text',['CREATE TABLE items(t TEXT COLLATE NOCASE,u INT);CREATE INDEX names ON items(t,u);INSERT INTO items VALUES (\'a\',1),(\'A\',2),(\'B\',1),(\'b\',1),(NULL,1),(NULL,2);ANALYZE;'+stats]
    yield 'unique',['CREATE TABLE items(k TEXT UNIQUE,v INTEGER);INSERT INTO items VALUES(\'X\',2),(\'Y\',3),(NULL,4),(NULL,5);ANALYZE;'+stats]

    yield 'without-rowid',['CREATE TABLE flat(a INTEGER,b TEXT,c INTEGER,PRIMARY KEY(a,b)) WITHOUT ROWID;CREATE INDEX extra ON flat(c);INSERT INTO flat VALUES(3,4,0),(1,2,1),(3,2,0);ANALYZE;'+stats]
    yield 'composite',[schema+rows(120,4)+'CREATE INDEX details ON stock(category,quantity COLLATE BINARY,title DESC); ANALYZE;'+stats,
                       'PRAGMA analysis_limit=8; ANALYZE details;'+stats,'PRAGMA analysis_limit=0; ANALYZE stock;'+stats]
    yield 'row-dependent',['CREATE TABLE t(a,b);CREATE INDEX l ON t(a);INSERT INTO t VALUES(2,1),(1,2),(4,1),(3,1);ANALYZE;EXPLAIN QUERY PLAN SELECT * FROM t WHERE a=b;'+stats]
    yield 'unindexed',['CREATE TABLE t(a,b);INSERT INTO t VALUES (1,2),(2,2);ANALYZE;EXPLAIN QUERY PLAN SELECT * FROM t WHERE rowid>1 AND rowid<4;'+stats]

def execute(exe,path,sql,readonly=False):
    p=subprocess.run([exe,*(['-readonly'] if readonly else []),path,sql],capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr

def excerpt(r):
    return [r[0],*(s[:160].decode('utf8','replace') for s in r[1:])]

def digest(path):
    return sha256(path.read_bytes()).hexdigest() if path.exists() else None

rows_checked=[]
with TemporaryDirectory() as work:
    for label,script in scripts():
        left=Path(work)/(label+'-oracle.db')
        right=Path(work)/(label+'-blood.db')
        for step,sql in enumerate(script):
            a=execute(ref,left,sql)
            b=execute(sub,right,sql)
            hashes=[digest(left),digest(right)]
            c=execute(ref,left,read,True)
            d=execute(sub,right,read,True)
            exact=a==b and c==d and c[0]==0 and hashes[0]==hashes[1] and bool(hashes[0]) and hashes==[digest(left),digest(right)]
            rec=dict(label=label,step=step,hashes=hashes,exact=exact)
            if not exact:
                rec.update(sql=sql[:180],expected=excerpt(a),got=excerpt(b),read_expected=excerpt(c),read_got=excerpt(d))
                print(label,step,'write',a==b,'reopen',c==d,'image',hashes[0]==hashes[1])
            rows_checked.append(rec)
ok=sum(r['exact'] for r in rows_checked)
report=dict(total=len(rows_checked),passed=ok,checks=rows_checked)
Path(sys.argv[3] if len(sys.argv)>3 else 'analyze-maintenance.json').write_text(json.dumps(report,indent=2))
print(f"{ok}/{len(rows_checked)} exact write, image and read-only reopen checks")
sys.exit(int(ok!=len(rows_checked)))
