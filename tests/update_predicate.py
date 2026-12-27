#!/usr/bin/env python3
"""Check byte-exact column updates across commit, rollback, failure and restarts."""
import argparse, json, subprocess, tempfile
from pathlib import Path


def cases():
    status='SELECT changes(),total_changes(),last_insert_rowid();'
    read='SELECT count(*),sum(points),sum(bucket),max(label) FROM t;PRAGMA integrity_check;'
    for width,n in ((512,18),(1024,180),(4096,1000),(65536,128)):
        rows=','.join(f"({k},{k%20},{k*37%1009},'item-{k:06}')" for k in range(1,n+1))
        seed=f'PRAGMA page_size={width};CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER NOT NULL, label TEXT);INSERT INTO t VALUES '+rows+';'
        high=min(n,100)
        inc=f'UPDATE t SET points=points+1 WHERE k<={high};'
        for mode in ('OFF','ON','FAST'):
            prefix=f'PRAGMA secure_delete={mode};'
            def trace(name,steps):
                return f'{width}-{mode}-{name}',seed,[prefix+s for s in steps]
            yield trace('txn',[
                'BEGIN;'+inc+'ROLLBACK;'+status+read,
                'BEGIN;'+inc+'SAVEPOINT s;UPDATE t SET points=points-1;ROLLBACK TO s;RELEASE s;COMMIT;'+status+read,
                'UPDATE t SET points=points;'+status+read,
                'UPDATE t SET points=42 WHERE k<0;'+status+read,
                'UPDATE t SET label=\'test-123456\',points=points+3 WHERE k=7;'+status+read,
                'BEGIN;DELETE FROM t WHERE k<=4;UPDATE t SET points=points+2 WHERE k>4;ROLLBACK;'+status+read,
                read])
            yield trace('resize',[
                "UPDATE t SET label='tiny' WHERE k=4;"+status+read,
                "UPDATE t SET label='changed' WHERE k=4;"+status+read,
                'UPDATE t SET bucket=bucket-1,points=points+1 WHERE k<8;'+status+read,
                "UPDATE t SET label=label||'!' WHERE k=4;"+status+read,
                read])
            yield trace('rollback',[
                'BEGIN;DELETE FROM t WHERE k<=8;ROLLBACK;'+status+read,
                'BEGIN;UPDATE t SET points=points+1;ROLLBACK;'+status+read,
                'BEGIN;DELETE FROM t WHERE k=3;INSERT INTO t VALUES(3,3,111,\'item-000003\');ROLLBACK;'+status+read,
                'BEGIN;DELETE FROM t WHERE k>=1;ROLLBACK;'+status+read,
                'UPDATE t SET points=points*2 WHERE k=8;'+status+read])
            yield trace('reject',[
                'UPDATE t SET points=NULL WHERE k=2;',
                'BEGIN;'+inc+'UPDATE t SET points=NULL WHERE k=2;ROLLBACK;',
                'PRAGMA query_only=ON;'+inc,
                'UPDATE t SET k=2 WHERE k=4;',
                'UPDATE t SET points=points+1 WHERE k=7 RETURNING k,points;'+status+read])


def run(exe,path,sql):
    p=subprocess.run([exe,path],input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return p.returncode,p.stdout,p.stderr


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('report',type=Path,nargs='?')
    args=parser.parse_args()
    total=traces=0
    failed=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        previous=''
        for name,seed,steps in cases():
            traces+=1
            if seed!=previous:
                a.unlink(missing_ok=True)
                assert run(args.oracle,a,seed)==(0,b'',b'')
                original=a.read_bytes()
                previous=seed
            a.write_bytes(original)
            b.write_bytes(original)
            for i,sql in enumerate(steps,1):
                total+=1
                first=run(args.oracle,a,sql)
                second=run(args.engine,b,sql)
                x,y=a.read_bytes(),b.read_bytes()
                check=run(args.oracle,b,'PRAGMA integrity_check;')
                if first==second and x==y and check==(0,b'ok\n',b''):continue
                error=dict(name=name,step=i)
                if first!=second:error['streams']=[repr(first),repr(second)]
                if x!=y:error['bytes']=[len(x),len(y),next((n for n,(p,q) in enumerate(zip(x,y)) if p!=q),min(len(x),len(y)))]
                if check!=(0,b'ok\n',b''):error['integrity']=repr(check)
                failed.append(error)
                if len(failed)<8:print(error,flush=True)
    print(f'{total-len(failed)}/{total} exact steps across {traces} histories')
    if args.report:args.report.write_text(json.dumps(dict(total=total,traces=traces,failures=failed),indent=2)+'\n')
    return int(bool(failed))


if __name__=='__main__':raise SystemExit(main())
