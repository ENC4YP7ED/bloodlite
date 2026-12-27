#!/usr/bin/env python3
"""Compare EXPLAIN UPDATE, DELETE and INSERT SELECT bytecode, shell output, errors and unchanged database bytes."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    setup="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
    ia='CREATE INDEX ia ON t(a);'
    ib='CREATE INDEX ib ON t(b);'
    ux='CREATE UNIQUE INDEX ux ON t(a);'
    ab='CREATE INDEX ab ON t(a,b);'
    mutations=['DELETE FROM t','UPDATE t SET a=upper(a)','UPDATE t SET b=b+1',"UPDATE t SET a='green',b=0"]
    for ix in [ia,ib,ia+ib,ux,ab]:
        for where in ['',' WHERE k=2',' WHERE k>4',' WHERE k BETWEEN 2 AND 5',' WHERE rowid<8',' WHERE k>=2 AND k<8']:
            for stmt in mutations:
                yield 'rowid',setup+ix,stmt+where
    for ix,where in [(ia,"a='red'"),(ib,'b=2'),(ux,"a='red'"),(ia+ib,"a='red'"),(ia+ib,'b=2'),(ab,"a='red'")]:
        for stmt in mutations:
            yield 'equality',setup+ix,stmt+' WHERE '+where
    for ix,terms in [(ia,["a>='red'","a<'x'","a IS NULL","a IS NOT NULL","a BETWEEN 'b' AND 'z'"]),
                     (ib,["b>2","b<=8","b BETWEEN 1 AND 6","b>=1 AND b<7","b IS NULL"])]:
        for term in terms:
            for stmt in mutations:
                yield 'range',setup+ix,stmt+' WHERE '+term
    for ix in ['',ia,ib,ux]:
        for where in ['', ' WHERE k=2',' WHERE k>=4',' WHERE k BETWEEN 2 AND 5'," WHERE a='red'"," WHERE b>4"]:
            for stmt in mutations:
                for tail in [" RETURNING *"," RETURNING rowid,a"]:
                    yield 'returning',setup+ix,stmt+where+tail

    for index,terms in [
        (ab,["a='red' AND b=2","a='blue' AND b>=1","a='red' AND b BETWEEN 2 AND 9"]),
        (ia,["a='red' AND b>1","a>'blue' AND b<8","a='blue' AND b=2"]),
        ('CREATE INDEX idesc ON t(b DESC);',["b>2","b<=8","b BETWEEN 1 AND 6","b=1"]),
        (ux,["a IS NULL","a IS NOT NULL","a>'red'","a='red' AND b<7"])
    ]:
        for term in terms:
            for stmt in mutations:
                for tail in [""," RETURNING a,k"]:
                    yield 'compound',setup+index,stmt+' WHERE '+term+tail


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
