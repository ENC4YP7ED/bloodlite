#!/usr/bin/env python3
"""Compare the map, freelist, schema roots, relocated payloads and CLI after every reopen."""
from pathlib import Path
import tempfile,subprocess,sys,json,argparse

def run(exe,path,sql):
    p=subprocess.run([exe,str(path)],input=(sql+'\n').encode(),capture_output=True,timeout=30)
    return p.returncode,p.stdout,p.stderr

def cases():
    status='PRAGMA auto_vacuum;PRAGMA page_count;PRAGMA freelist_count;SELECT name,rootpage FROM sqlite_schema ORDER BY rowid;'
    setup="CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);"
    yield 'incremental-vacuum',["PRAGMA page_size=512;PRAGMA auto_vacuum=INCREMENTAL;VACUUM;",setup,"DELETE FROM t;DROP INDEX ix;PRAGMA incremental_vacuum(1);","PRAGMA auto_vacuum;PRAGMA page_count;"]
    yield 'full-vacuum',["PRAGMA auto_vacuum=FULL;",setup,"DROP TABLE t;","PRAGMA page_count;"]
    for mode in ('FULL','INCREMENTAL','NONE','1','2','0','3','YES'):
        yield f'pragma-{mode}',[f'PRAGMA auto_vacuum={mode}; PRAGMA auto_vacuum;',status]
    yield 'convert',['CREATE TABLE a(x);INSERT INTO a VALUES(1);','PRAGMA auto_vacuum=FULL;PRAGMA auto_vacuum;','PRAGMA auto_vacuum=INCREMENTAL;VACUUM;PRAGMA auto_vacuum;','PRAGMA auto_vacuum=NONE; VACUUM;PRAGMA auto_vacuum;',status]
    yield 'switch',['PRAGMA auto_vacuum=FULL;','PRAGMA auto_vacuum=FULL;','PRAGMA auto_vacuum=2;','PRAGMA auto_vacuum=0;PRAGMA auto_vacuum;','PRAGMA auto_vacuum=1;',status]
    for width in [512,1024,4096]:
        for mode in ['FULL','INCREMENTAL']:
            start=f'PRAGMA page_size={width};PRAGMA auto_vacuum={mode};'
            k=f'{width}-{mode}-'
            roots='CREATE TABLE a(x);CREATE TABLE b(y);CREATE TABLE c(z);INSERT INTO c VALUES(99);'
            clear='PRAGMA incremental_vacuum;'
            yield k+'roots',[start,roots,'DROP TABLE b;',status,'SELECT * FROM c;',clear,'CREATE TABLE d(n);',status]
            yield k+'drop',[start,setup,'DROP TABLE t;',status,'PRAGMA incremental_vacuum(1);',clear,status]
            yield k+'journal',[start,roots,'BEGIN;DROP TABLE b;PRAGMA page_count;PRAGMA freelist_count;ROLLBACK;',status,'BEGIN;DROP TABLE b;PRAGMA page_count;PRAGMA freelist_count;COMMIT;PRAGMA page_count;',status]
            yield k+'empty-rebuild',[start,'CREATE TABLE previous(x);','DROP TABLE previous;','VACUUM;',status,'CREATE TABLE again(y);',status]
            yield k+'drop-newest',[start,roots,'DROP TABLE c;',status,'CREATE TABLE d(n);',status]
            table='CREATE TABLE a(x);'
            for count in (1,5,12,105,143):
                data=f'INSERT INTO a VALUES(zeroblob({(width-4)*count}));'
                yield k+f'overflow-{count}',[start,table,data,status,'DELETE FROM a;',status,'PRAGMA incremental_vacuum(2);',clear,status]
            move='CREATE TABLE a(x);CREATE TABLE b(y);'+f'INSERT INTO a VALUES(zeroblob({(width-4)*4}));INSERT INTO b VALUES(zeroblob({(width-4)*7}));'
            yield k+'relocate',[start,move,'DELETE FROM a;',status,'PRAGMA incremental_vacuum(2);',clear,'SELECT length(y) FROM b;',status]
            rows=','.join(f"({i},'{i:05}"+'x'*50+"')" for i in range(1,151))
            tree='CREATE TABLE t(k INTEGER PRIMARY KEY,a UNIQUE);INSERT INTO t VALUES'+rows+';'
            yield k+'tree',[start,tree,status,'SELECT COUNT(*) FROM t;','DELETE FROM t;',status,clear,status]
            yield k+'late-root',[start,table,'INSERT INTO a VALUES(zeroblob(6600));','CREATE TABLE b(y);',status,'SELECT length(x) FROM a;']
            yield k+'switches',[start,setup,'PRAGMA auto_vacuum=INCREMENTAL;','PRAGMA auto_vacuum=FULL;',status,'PRAGMA auto_vacuum=NONE; VACUUM;',status]
            yield k+'drop-earlier',[start,roots,'CREATE INDEX ix ON c(z);','DROP TABLE a;',status,'SELECT * FROM c;',clear,status]
            yield k+'group-drop',[start,setup,'CREATE TABLE b(a);INSERT INTO b VALUES(11);','DROP TABLE t;',status,'SELECT * FROM b;',clear,status]
            yield k+'index-root',[start,'CREATE TABLE t(k INTEGER PRIMARY KEY,a);INSERT INTO t VALUES'+rows+';','CREATE INDEX ix ON t(a);',status,'SELECT COUNT(*) FROM t;',clear]
            yield k+'relocate-tree',[start,'CREATE TABLE a(x);CREATE TABLE t(k INTEGER PRIMARY KEY,a UNIQUE);',f'INSERT INTO a VALUES(zeroblob({(width-4)*5}));','INSERT INTO t VALUES'+rows+';','DELETE FROM a;',status,'PRAGMA incremental_vacuum(2);',clear,status]
            yield k+'limbo',[start,'CREATE TABLE a(x);CREATE TABLE b(y);',f'INSERT INTO a VALUES(zeroblob({(width-4)*15}));INSERT INTO b VALUES(zeroblob({(width-4)*3}));','DELETE FROM a;',status,'PRAGMA incremental_vacuum(2);',clear,'SELECT length(y) FROM b;',status]
            yield k+'toggle',[start,move,'DELETE FROM a;','PRAGMA auto_vacuum=FULL;',status]
            yield k+'recycle',[start,table,f'INSERT INTO a VALUES(zeroblob({(width-4)*11}));','DELETE FROM a;',f'INSERT INTO a VALUES(zeroblob({(width-4)*6}));',status,clear,status]
            yield k+'wider-map',[start,table,'INSERT INTO a VALUES(zeroblob(137000));','DELETE FROM a;','PRAGMA incremental_vacuum(142);',status,clear,status]
            yield k+'abort',[start,setup,'BEGIN;DROP INDEX ix;PRAGMA incremental_vacuum(3);ROLLBACK;',status]

def compare(a,b):
    if a==b:return ''
    p=next((k for k,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    return f'byte {p}: {a[p:p+8].hex()} vs {b[p:p+8].hex()}, bytes {len(a)}/{len(b)}'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        for name,steps in cases():
            a.unlink(missing_ok=True)
            b.unlink(missing_ok=True)
            result=dict(name=name,steps=len(steps),differences=[])
            for j,sql in enumerate(steps):
                first=run(opt.oracle,a,sql)
                second=run(opt.engine,b,sql)
                assert first[0]==0,(sql,first)
                expected=a.read_bytes() if a.exists() else b''
                actual=b.read_bytes() if b.exists() else b''
                error=compare(expected,actual)
                if first!=second:error='cli '+repr(second)[:100]+' expected '+repr(first)[:70]
                if actual and run(opt.oracle,b,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):error='integrity'
                if error:result['differences'].append([j,error])
            if result['differences']:print(name,result['differences'][0],flush=True)
            res.append(result)
    passed=sum(not r['differences'] for r in res)
    total=sum(r['steps']for r in res)
    matched=total-sum(len(r['differences']) for r in res)
    print(f'{passed}/{len(res)} traces, {matched}/{total} exact steps')
    if opt.report:opt.report.write_text(json.dumps(dict(passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
