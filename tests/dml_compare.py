#!/usr/bin/env python3
"""Compare EXPLAIN INSERT bytecode, shell output, errors and unchanged database bytes."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    designs=[
        ('a,b',''),('a INTEGER,b TEXT',''),('a INTEGER PRIMARY KEY,b TEXT',''),
        ('a TEXT,b INTEGER PRIMARY KEY',''),('a INT NOT NULL,b TEXT UNIQUE',''),
        ('a TEXT PRIMARY KEY,b INT',''),('a INTEGER PRIMARY KEY,b TEXT NOT NULL UNIQUE',''),
        ('a INT,b REAL','CREATE INDEX ix ON t(b DESC);'),
        ('a INTEGER PRIMARY KEY,b TEXT','CREATE INDEX ix ON t(b);'),
        ('a INTEGER PRIMARY KEY,b TEXT UNIQUE','CREATE INDEX ix ON t(a);'),
        ('a TEXT DEFAULT 13,b BLOB',''),('a INT NOT NULL DEFAULT 7,b TEXT NOT NULL DEFAULT \'abc\'','')]
    for j,(columns,index) in enumerate(designs):
        ddl=f'CREATE TABLE t({columns});'+index
        for mode in ['OR ABORT','OR FAIL','OR ROLLBACK','OR IGNORE','OR REPLACE','REPLACE']:
            prefix='REPLACE' if mode=='REPLACE' else 'INSERT '+mode
            for body in ["VALUES (4,2)","VALUES (NULL,'one')","(b) VALUES(7)","(a) VALUES(4)","DEFAULT VALUES"]:
                yield 'policy',ddl,f'{prefix} INTO t {body}'
        for body in ['VALUES(4,2),(5,3)',"VALUES(NULL,'x'),(2,'y'),(3,NULL)",'(b) VALUES(7),(8)','(a) VALUES(4),(NULL)',
                     "(b,a) VALUES('John',3),('Alice',4)","VALUES(-1,-2.5),(1,3.75)"]:
            yield 'multiple',ddl,'INSERT INTO t '+body
        for values in ["1+2,'a'||'b'","10-3,6*7","1<<4,23%5","length('hi'),upper('abc')","abs(-6),lower('A')",
                       "CAST(4 AS INTEGER),CAST(2 AS TEXT)","1=2,3<4","~7,not 0","coalesce(NULL,1),ifnull(NULL,'x')"]:
            yield 'expression',ddl,f'INSERT INTO t VALUES({values})'
        for values in ['?,?',':x,:x','?2,?1','@name,$name','?3,?',':k,7','1,:name']:
            yield 'parameter',ddl,f'INSERT INTO t VALUES({values})'
        for body in ["VALUES(4,2) RETURNING *","VALUES(NULL,'b') RETURNING rowid","(b) VALUES(5) RETURNING b,a",
                     "(a) VALUES(1) RETURNING a","DEFAULT VALUES RETURNING *"]:
            yield 'returning',ddl,'INSERT INTO t '+body
        for body in ['VALUES(1)','VALUES(1,2,3)','(a) VALUES(4,5)','(a,b) VALUES(7)','VALUES()','(unknown) VALUES(1)','(a,b) VALUES(1,2),(3)']:
            yield 'arity',ddl,'INSERT INTO t '+body
    for extra in ['','CREATE INDEX ix ON t(b);','CREATE UNIQUE INDEX ux ON t(b);']:
        ddl='CREATE TABLE t(a INTEGER PRIMARY KEY,b TEXT);'+extra
        for mode in ['OR IGNORE','OR FAIL','OR REPLACE','OR ROLLBACK']:
            for body in ['VALUES(1,2),(2,3)','(b) VALUES(1),(2)','VALUES(1,2) RETURNING *']:
                yield 'combined',ddl,f'INSERT {mode} INTO t {body}'

    for j,(columns,index) in enumerate(designs):
        ddl=f'CREATE TABLE t({columns});'+index
        for body in ["VALUES (4,2),(5,3)", "(a) VALUES (9),(10)", "(b) VALUES ('a'),('b')",
                     "(b,a) VALUES ('q',4),('z',5)","VALUES(1+2, upper('hi')),(7,2)"]:
            for policy in ['',' OR IGNORE',' OR REPLACE']:
                yield 'spool',ddl,f'INSERT{policy} INTO t {body} RETURNING *'
        for body in ['SELECT 1,2',"SELECT 1+2,upper('x')","(a) SELECT 1 UNION ALL SELECT 2",
                     '(b) SELECT 1+2 UNION ALL SELECT 2*3','(b,a) SELECT 7,9','SELECT 1,2 UNION ALL SELECT 3,4']:
            for tail in ['',' RETURNING *']:
                yield 'constants',ddl,'INSERT INTO t '+body+tail
    for columns in ['a INTEGER PRIMARY KEY,b TEXT','a INTEGER PRIMARY KEY,b TEXT UNIQUE','a INT NOT NULL,b ANY','a BLOB,b REAL']:
        for index in ['','CREATE INDEX ix ON t(b DESC);']:
            ddl=f'CREATE TABLE t({columns}) STRICT;'+index
            for body in ["VALUES(4,2)","DEFAULT VALUES","(b) VALUES(3)","VALUES(?,?)","VALUES(1,2),(3,4)"]:
                for tail in ['',' RETURNING *']:
                    yield 'strict',ddl,'INSERT INTO t '+body+tail
    for columns in ['a INTEGER PRIMARY KEY AUTOINCREMENT,b TEXT','a INTEGER PRIMARY KEY AUTOINCREMENT,b TEXT UNIQUE','a INT,b INTEGER PRIMARY KEY AUTOINCREMENT']:
        for index in ['','CREATE INDEX ix ON t(b DESC);']:
            ddl=f'CREATE TABLE t({columns});'+index
            for body in ['VALUES(4,2)','DEFAULT VALUES','(b) VALUES(3)','VALUES(?,?)','VALUES(1,2),(3,4)','(b) VALUES(1),(2)','SELECT 1,2']:
                for tail in ['',' RETURNING *']:
                    yield 'automatic',ddl,'INSERT INTO t '+body+tail


def run(program,root,sql):
    path=root/'test.db'
    path.unlink(missing_ok=True)
    p=subprocess.run([program,'test.db'],input=sql.encode(),capture_output=True,timeout=10,cwd=root)
    return p.returncode,p.stdout,p.stderr,path.read_bytes() if path.exists() else None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=5)
    parser.add_argument('--mode',choices=['raw','listing','both'],default='both')
    args=parser.parse_args()
    programs=[x.resolve() for x in [args.sqlite3,args.bloodlite]]
    if programs[0].samefile(programs[1]):
        raise SystemExit('Choose independent executables.')
    total,fail=Counter(),Counter()
    with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
        for name,ddl,stmt in cases():
            if args.group and name not in args.group.split(','):
                continue
            for mode in ['raw','listing']:
                if args.mode not in ['both',mode]:
                    continue
                pre='.explain off\n.mode quote\n' if mode=='raw' else ''
                sql=pre+ddl+'\nEXPLAIN '+stmt+';\nSELECT count(*) FROM t;\n'
                a,b=[run(exe,Path(root),sql) for exe,root in zip(programs,[left,right])]
                total[name]+=1
                if a!=b or a[0]<0 or b[0]<0:
                    fail[name]+=1
                    if fail[name]<=args.examples:
                        x,y=a[1].splitlines(),b[1].splitlines()
                        k=next((k for k,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y)))
                        print('FAIL',name,total[name],mode,ddl,stmt,repr(a[2] or (x+[b''])[k])[:125],repr(b[2] or (y+[b''])[k])[:125],
                              'database' if a[3]!=b[3] else '',flush=True)
    for name,n in total.items():
        print(f'{name} {n-fail[name]}/{n}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
