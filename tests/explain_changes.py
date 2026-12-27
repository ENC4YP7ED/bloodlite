#!/usr/bin/env python3
"""Compare EXPLAIN for rowid changes, conflict resolution and computed RETURNING terms."""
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
    for ix in ['',ia,ib,ux,ia+ib]:
        ddl=setup+ix
        for where in ['',' WHERE k=2',' WHERE k>4',' WHERE k BETWEEN 2 AND 5'," WHERE a='red'"," WHERE b>=4"]:
            for assignment in ['k=k+10','rowid=23','_rowid_=rowid-1,a=upper(a)']:
                for tail in ['', ' RETURNING k,a,b']:
                    yield 'rowid',ddl,'UPDATE t SET '+assignment+where+tail
        for policy in ['IGNORE','FAIL','ROLLBACK','ABORT']:
            for where in [' WHERE k=2',' WHERE b>=4']:
                yield 'conflict',ddl,f'UPDATE OR {policy} t SET k=7'+where
    for ix in ['',ia,ib,ux,ia+ib]:
        for where in [' WHERE k=2',' WHERE b>=4'," WHERE a='red'"]:
            for tail in [""," RETURNING k+1,upper(a)"]:
                yield 'replace',setup+ix,'UPDATE OR REPLACE t SET k=7'+where+tail
    for where in [' WHERE k=2',' WHERE b>=4'," WHERE a='red'"]:
        for tail in [""," RETURNING k+1,upper(a)"]:
            yield 'replace',setup+ux,"UPDATE OR REPLACE t SET a='green'"+where+tail
    for ix in ['',ia,ux]:
        for stmt in ["INSERT INTO t VALUES(11,'rose',8)","UPDATE t SET b=b+1 WHERE k=2",
                     "UPDATE t SET a=upper(a) WHERE a='red'","DELETE FROM t WHERE k>4","DELETE FROM t WHERE a='red'"]:
            for terms in ["k+1,upper(a),b*2","a||'!', abs(b)","CAST(a AS BLOB),typeof(b)",
                          "lower(a)||b,length(a),substr(a,1,2)","b=4,a IS NULL, b+k", "ifnull(a,'z'),coalesce(a,b)",
                          "1,2,'word',abs(3),length(a)","k+2 AS z, a||a AS both, b*10"]:
                yield 'computed',setup+ix,stmt+' RETURNING '+terms
    for ix in ['',ia]:
        ddl=setup.replace('k INTEGER PRIMARY KEY','k INT')+ix
        for stmt in ["UPDATE t SET rowid=23","UPDATE t SET oid=_rowid_+100"]:
            for tail in [" WHERE rowid=1"," WHERE b>4"," WHERE b>=1 RETURNING rowid,a"]:
                yield 'hidden',ddl,stmt+tail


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
