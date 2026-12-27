#!/usr/bin/env python3
"""Compare EXPLAIN UPDATE, DELETE and INSERT SELECT bytecode, shell output, errors and unchanged database bytes."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    seed="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
    for query in ["UPDATE t SET a=upper(a) WHERE k=2","DELETE FROM t WHERE k>4","INSERT INTO t(a,b) SELECT a,b+1 FROM t"]:
        yield 'seed',seed,query
    for extra in ["", " WHERE rowid>=2", " WHERE rowid=5", " WHERE rowid<6"]:
        for body in ["(a,b) SELECT a,b+1", "(a) SELECT a", "(b) SELECT b","(a,b) SELECT upper(a),b"," SELECT k,a,b"]:
            for tail in [""," RETURNING *"]:
                yield 'cross',seed+" CREATE TABLE src(k INTEGER PRIMARY KEY,a TEXT,b INT);",'INSERT INTO t'+body+' FROM src'+extra+tail
    for schema in ['k INTEGER PRIMARY KEY,a TEXT,b INT','k INT,a TEXT,b INT','k INTEGER PRIMARY KEY,a TEXT NOT NULL,b INT']:
        ddl=f"CREATE TABLE t({schema}); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,'gray',6);"
        where=['',' WHERE k=2',' WHERE k>4',' WHERE k<=8',' WHERE k BETWEEN 2 AND 5',
               " WHERE a='red'",' WHERE b>=6',' WHERE rowid=5',' WHERE rowid>=2',' WHERE 0',' WHERE a IS NOT NULL']
        for clause in where:
            yield 'delete',ddl,'DELETE FROM t'+clause
            for update in ['a=upper(a)','a=lower(a),b=3','b=b+1',"a='pink'",'b=0']:
                yield 'update',ddl,'UPDATE t SET '+update+clause
        for clause in ['', ' WHERE k=2',' WHERE k>4'," WHERE b>2"]:
            for body in ['(a,b) SELECT a,b+1','(a) SELECT a','(b) SELECT b','(a,b) SELECT upper(a),b','SELECT k,a,b']:
                yield 'producer',ddl,'INSERT INTO t'+(' ' if body.startswith('SELECT') else '')+body+' FROM t'+clause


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
                sql=pre+ddl+'\nEXPLAIN '+stmt+';\nSELECT rowid,* FROM t ORDER BY rowid;PRAGMA integrity_check;\n'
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
