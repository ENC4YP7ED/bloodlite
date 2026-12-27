#!/usr/bin/env python3
"""Compare index predicate tests and computed keys, including old and new row images."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    setup="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
    keys=[
        ('partial','a','b>0'),('partial','b','a IS NOT NULL'),('partial','a','a IS NOT NULL'),
        ('expression','lower(a)',''), ('expression','b+1',''),('expression','abs(b)',''),
        ('expression','length(a)',''),('mixed','lower(a)','a IS NOT NULL'),
        ('mixed','lower(a),b DESC','b>0'),('mixed','b','length(a)>0'),
    ]
    for kind,key,condition in keys:
        for unique in ['', 'UNIQUE ']:
            ddl=setup+f"CREATE {unique}INDEX ix ON t({key})"+(' WHERE '+condition if condition else '')+';'
            for action in [
                "INSERT INTO t VALUES(11,'rose',8)","INSERT INTO t(a,b) VALUES('iris',4)",
                "INSERT OR IGNORE INTO t VALUES(2,'red',3)","INSERT OR REPLACE INTO t VALUES(2,'red',3)",
                "INSERT INTO t VALUES(10,'rose',1),(11,'iris',2)",
                "UPDATE t SET a='green' WHERE k=2","UPDATE t SET b=4 WHERE k>1",
                "UPDATE t SET a=upper(a),b=b+1 WHERE k=2","UPDATE t SET k=k+10 WHERE k=2",
                "DELETE FROM t WHERE k>2","DELETE FROM t WHERE k=2",
            ]:
                yield kind,ddl,action
            for action in ["INSERT INTO t VALUES(11,'rose',8)","UPDATE t SET a='green' WHERE k=2","DELETE FROM t WHERE k>4"]:
                yield 'returning',ddl,action+' RETURNING k,upper(a),b+1'
    for key,predicate,term in [
        ("lower(a)","","lower(a)='red'"),("b+1","","b+1=5"),("a","b>0","a='blue' AND b>0"),
        ("a","b>0","a='red'"),("a","b>0","b>0"),("a","a IS NOT NULL","a='rose'")]:
        ddl=setup+f"CREATE INDEX ex ON t({key})"+(' WHERE '+predicate if predicate else '')+';'
        for stmt in ["DELETE FROM t","UPDATE t SET a='green'","UPDATE t SET b=5"]:
            for tail in [""," RETURNING *"]:
                yield 'lookup',ddl,stmt+' WHERE '+term+tail

    for event in ["AFTER INSERT","BEFORE UPDATE OF a","AFTER DELETE"]:
        for index in ["", "CREATE INDEX ex ON t(lower(a)) WHERE b>0;"]:
            ddl=setup+index+f"CREATE TRIGGER tr {event} ON t BEGIN SELECT 1; END;"
            for stmt in ["INSERT INTO t VALUES(11,'rose',8)","UPDATE t SET b=b+1 WHERE k>4","DELETE FROM t WHERE k>4"]:
                if stmt.startswith('INSERT') and event.endswith('INSERT'):
                    continue
                if stmt.startswith('DELETE') and event.endswith('DELETE'):
                    continue
                for tail in [""," RETURNING k,a"]:
                    yield 'inactive-trigger',ddl,stmt+tail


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
