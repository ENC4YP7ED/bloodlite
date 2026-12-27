#!/usr/bin/env python3
"""Replay from empty, compare every closed image and both streams, reopen, repeat."""
import argparse, json, hashlib, subprocess, tempfile, os
from pathlib import Path
from itertools import product

def cases():
    status="SELECT changes(),total_changes(),last_insert_rowid();"
    read="SELECT count(*),min(k),max(k),sum(k) FROM t;PRAGMA integrity_check;"
    for size,enc in product([512,1024,4096,65536],["UTF-8","UTF-16le","UTF-16be"]):
        pre=f"PRAGMA page_size={size}; PRAGMA encoding='{enc}';"
        setup=pre+"CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT NOT NULL DEFAULT 'é',y BLOB);"
        ins=lambda k:f"INSERT INTO t VALUES({k},'row-{k}-λ',x'0301');"
        many=lambda a,b: ''.join(ins(i) for i in range(a,b))
        yield f'{size}-{enc}-separate',[
            setup+ins(-4)+ins(-3)+"INSERT INTO t DEFAULT VALUES;"+status,
            ins(0)+ins(127)+ins(128)+ins(16384)+status,
            "BEGIN;"+many(16385,16450)+status+"COMMIT;"+read,
            "INSERT INTO t(x) VALUES('end');"+read,
            ins(0),read]
        yield f'{size}-{enc}-markers',[
            setup+"BEGIN;"+many(1,21)+"SAVEPOINT s;"+many(21,40)+"ROLLBACK TO s;RELEASE s;"+status+"COMMIT;"+read,
            "BEGIN;"+many(50,90)+"ROLLBACK;"+status+read,
            "SAVEPOINT outer1;"+many(21,27)+"SAVEPOINT inner1;"+ins(27)+"ROLLBACK TO inner1;RELEASE outer1;"+read,
            "BEGIN;"+ins(27)+ins(28)+"COMMIT;"+status+read,read]
        yield f'{size}-{enc}-lists',[
            setup+"INSERT INTO t(k) VALUES(-33),(NULL),(-400),(NULL),(12),(7),(NULL);SELECT k,x FROM t ORDER BY k;",
            "INSERT INTO t(k) VALUES(14),(15),(13);",read,
            "INSERT OR IGNORE INTO t(k) VALUES(13),(20),(21),(20),(NULL);"+status+read,
            "INSERT OR REPLACE INTO t(k) VALUES(13),(20),(22);"+status+read,read]
        yield f'{size}-{enc}-splits',[
            setup+"BEGIN;"+many(1,355)+"COMMIT;"+read,
            "BEGIN;"+many(355,415)+"COMMIT;"+read,
            "INSERT INTO t VALUES(415,'blob',zeroblob(4700));"+read,
            ins(416)+ins(417)+status+read,read]
        yield f'{size}-{enc}-edits',[
            setup+many(1,9)+"DELETE FROM t WHERE k=3;"+ins(9)+ins(10)+read,
            ins(3)+ins(11)+"UPDATE t SET k=25 WHERE k=4;"+ins(26)+read,
            "INSERT INTO t(k,x) VALUES(30,NULL);",read,ins(31)+read]
    for modifier,decl in [('strict'," STRICT"),('normal','')]:
        setup="CREATE TABLE t(k INTEGER PRIMARY KEY, s TEXT, n INT GENERATED ALWAYS AS (length(s)) STORED, CHECK(length(s)<6))"+decl+";"
        yield modifier,[setup+"INSERT INTO t(s) VALUES('abc');INSERT INTO t(s) VALUES('de');",
            "INSERT INTO t(s) VALUES('badbad');","INSERT INTO t(s) VALUES('ok') RETURNING k,s,n;"+status,"SELECT * FROM t;PRAGMA integrity_check;"]
    for typ,setup in [
        ('unique',"CREATE UNIQUE INDEX ux ON t(x);"),
        ('trigger',"CREATE TRIGGER tr AFTER INSERT ON t BEGIN UPDATE t SET y=new.k WHERE k=new.k;END;"),
        ('extra',"CREATE TABLE other(z);INSERT INTO other VALUES(1);"),
        ('fk',"PRAGMA foreign_keys=ON;"),
        ('counts',"PRAGMA count_changes=ON;")]:
        yield typ,["CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y);"+setup+"BEGIN;"+many(1,9)+"COMMIT;"+status,
            ins(10)+"SELECT * FROM t ORDER BY k;",read]
    yield "rowid",["CREATE TABLE t(k TEXT);INSERT INTO t(rowid,k) VALUES(-8,'a');INSERT INTO t(k) VALUES('b');",
        "INSERT INTO t(rowid,k) VALUES(0,'c');INSERT INTO t(k) VALUES('d');"+status,
        "SELECT rowid,* FROM t ORDER BY rowid;PRAGMA integrity_check;"]
    yield "maxrow",["CREATE TABLE t(k INTEGER PRIMARY KEY);INSERT INTO t VALUES(-9223372036854775808);INSERT INTO t VALUES(NULL);",
        "INSERT INTO t VALUES(9223372036854775807);SELECT k FROM t ORDER BY k;",
        "SELECT k FROM t;PRAGMA integrity_check;"]
    yield "early-error",["CREATE TABLE t(k INTEGER PRIMARY KEY);INSERT INTO t VALUES(3);",
        "BEGIN;INSERT INTO t VALUES(4);INSERT INTO t VALUES(3);","SELECT * FROM t;PRAGMA integrity_check;"]
    yield "limit",["PRAGMA page_size=512; CREATE TABLE t(k INTEGER PRIMARY KEY,x,y);",
        "PRAGMA max_page_count=2;BEGIN;"+many(1,90)+"COMMIT;",read]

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
