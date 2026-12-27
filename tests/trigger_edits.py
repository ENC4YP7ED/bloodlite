#!/usr/bin/env python3
"""Compare storage before and after each AFTER-trigger update and reopen."""
import argparse, json, hashlib, subprocess, tempfile, os
from pathlib import Path
from itertools import product

def cases():
    status="SELECT changes(),total_changes(),last_insert_rowid();"
    read="SELECT k,x,hex(y) FROM t ORDER BY k;PRAGMA integrity_check;"
    for size,enc in product([512,4096],["UTF-8","UTF-16le"]):
        pre=f"PRAGMA page_size={size}; PRAGMA encoding='{enc}';"
        setup=pre+"CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y);"
        ins=lambda k:f"INSERT INTO t VALUES({k},'row-{k}-λ',x'0301');"
        many=lambda a,b: ''.join(ins(i) for i in range(a,b))
        for kind,body in [
            ('shrink',"UPDATE t SET y=new.k WHERE k=new.k;"),
            ('grow',"UPDATE t SET y=printf('new-%03d',new.k) WHERE k=new.k;"),
            ('multi',"UPDATE t SET y='temporary value' WHERE k=new.k;UPDATE t SET y=new.k WHERE k=new.k;"),
            ('same',"UPDATE t SET x=upper(x) WHERE k=new.k;"),
            ('guard',"UPDATE t SET y=0 WHERE k=new.k AND k%2=0;"),
        ]:
            trigger=f"CREATE TRIGGER tr AFTER INSERT ON t BEGIN {body}END;"
            yield f'{kind}-{size}-{enc}',[
                setup+trigger+"BEGIN;"+many(1,9)+"COMMIT;"+status,
                ins(10)+read, read,
                "INSERT INTO t VALUES(11,'row-11',x'0102'),(12,'row-12',x'0102'),(13,'row-13',x'0102');"+status,
                "BEGIN;"+ins(14)+"ROLLBACK;"+read,read]
    for extra in ["", "CREATE INDEX i ON t(x);", "CREATE INDEX iy ON t(y);"]:
        setup="CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y);"+extra
        tr="CREATE TRIGGER tr AFTER INSERT ON t BEGIN UPDATE t SET y=new.k WHERE k=new.k;END;"
        yield 'indexed-'+extra,[setup+tr+many(1,8),ins(10)+read,read]

    for size in [512,4096]:
        setup=f"PRAGMA page_size={size}; CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y);"
        trigger="CREATE TRIGGER tx AFTER UPDATE OF x ON t BEGIN UPDATE t SET y=new.k WHERE k=new.k;END;"
        yield f'updated-{size}',[setup+many(1,7)+trigger, "UPDATE t SET x='a replacement' WHERE k=3;"+status, read]
        first="CREATE TRIGGER ti AFTER INSERT ON t BEGIN UPDATE t SET x='this is longer' WHERE k=new.k;END;"
        yield f'nested-{size}',[setup+trigger+first+many(1,8),ins(10)+read,read]
        conditional="CREATE TRIGGER tc AFTER INSERT ON t WHEN new.k%2=0 BEGIN UPDATE t SET y=1 WHERE k=new.k;END;"
        yield f'when-{size}',[setup+conditional+"INSERT INTO t VALUES(1,'first','123456'),(2,'second','abc'),(3,'third','xyz');",read]

def run(exe,wd,sql):
    p=subprocess.run([exe,'case.db'],input=(sql+'\n').encode(),cwd=wd,capture_output=True,timeout=45)
    return dict(exit=p.returncode,stdout=p.stdout,stderr=p.stderr,files={x.name:x.read_bytes() for x in wd.iterdir() if x.is_file()})

def main():
    a=argparse.ArgumentParser()
    a.add_argument('oracle',type=Path);a.add_argument('engine',type=Path);a.add_argument('report',type=Path,nargs='?')
    args=a.parse_args()
    os.environ.update(TZ='UTC',LC_ALL='C')
    exes=[args.oracle.resolve(),args.engine.resolve()]
    traces=list(cases())
    failures=[]
    exact=0
    total=0
    for name,steps in traces:
        with tempfile.TemporaryDirectory() as d:
            paths=[Path(d)/k for k in ('oracle','engine')]
            for p in paths:p.mkdir()
            for step,sql in enumerate(steps,1):
                total+=1
                r,b=[run(exe,p,sql) for exe,p in zip(exes,paths)]
                if r==b:
                    exact+=1
                    continue
                issue=dict(name=name,step=step,sql=sql[:180])
                for key in ('exit','stdout','stderr'):
                    if r[key]!=b[key]:issue[key]=[str(r[key])[:140],str(b[key])[:140]]
                for key in sorted(set(r['files'])|set(b['files'])):
                    x=r['files'].get(key);y=b['files'].get(key)
                    if x==y: continue
                    if x is None or y is None: issue[key]='presence'
                    else: issue[key]=[len(x),len(y),next((i for i,(l,m) in enumerate(zip(x,y)) if l!=m),min(len(x),len(y)))]
                if len(failures)<8:print(issue)
                failures.append(issue)
    result=dict(exact=exact,total=total,traces=len(traces),failures=failures,sha256=[hashlib.sha256(e.read_bytes()).hexdigest() for e in exes])
    if args.report:args.report.write_text(json.dumps(result,indent=2)+'\n')
    print(f'{exact}/{total} exact steps across {len(traces)} histories')
    return int(bool(failures))
if __name__=='__main__':raise SystemExit(main())
