#!/usr/bin/env python3
"""Compare rowid range removals through rollback, nested markers, error recovery and reopen."""
import argparse, json, subprocess, tempfile
from pathlib import Path


def cases():
    status='SELECT changes(),total_changes(),last_insert_rowid();'
    read='SELECT count(*),sum(points),sum(bucket),max(label) FROM t;PRAGMA integrity_check;'
    for width,n in ((512,18),(1024,180),(4096,1000),(65536,128)):
        rows=','.join(f"({k},{k%20},{k*37%1009},'item-{k:06}')" for k in range(1,n+1))
        seed=f'PRAGMA page_size={width};CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER NOT NULL, label TEXT);INSERT INTO t VALUES '+rows+';'
        high=min(n//3,100 if width!=1024 else 20)
        remove=f'DELETE FROM t WHERE k<={high};'
        count='SELECT count(*) FROM t;'
        def trace(tag,steps):
            return f'{width}-{tag}',seed,steps
        yield trace('rollback',[
            'BEGIN;'+remove+count+'ROLLBACK;'+count+read,
            'BEGIN;'+remove+'ROLLBACK;'+count,
            'BEGIN;'+remove+status+read+'ROLLBACK;'+read,
            'BEGIN;'+remove,read])
        yield trace('mixed',[
            'BEGIN;'+remove+f"INSERT INTO t VALUES(1,1,1,'again');"+count+'ROLLBACK;'+read,
            'BEGIN;'+remove+'UPDATE t SET points=points+1;ROLLBACK;'+read,
            'BEGIN;'+remove+'DELETE FROM t WHERE bucket=7;ROLLBACK;'+read,
            'BEGIN;'+remove+'DELETE FROM t WHERE k=17 RETURNING label;ROLLBACK;'+read,
            'BEGIN;'+remove+'COMMIT;'+count,read])
        yield trace('nested',[
            'SAVEPOINT s;'+remove+'SAVEPOINT s;DELETE FROM t WHERE k=17;ROLLBACK TO s;RELEASE s;ROLLBACK TO s;RELEASE s;'+count+read,
            'BEGIN;SAVEPOINT one;'+remove+'ROLLBACK TO one;RELEASE one;COMMIT;'+status+read,
            'BEGIN;'+remove+'SAVEPOINT two;DELETE FROM t WHERE k=17;ROLLBACK TO two;RELEASE two;ROLLBACK;'+status+read])
        yield trace('errors',[
            'BEGIN;'+remove+f"INSERT OR ROLLBACK INTO t VALUES({n},1,1,'again');",
            'BEGIN;'+remove+'UPDATE OR ROLLBACK t SET points=NULL;',
            'BEGIN;'+remove+'ROLLBACK TO missing;',
            'BEGIN;'+remove+'DELETE FROM t WHERE missing=5;',
            'BEGIN;'+remove+'ROLLBACK;ROLLBACK;',
            'BEGIN;DELETE FROM t WHERE k IS NULL;COMMIT;'+status+read,read])
        for mode in ('OFF','ON','FAST'):
            prefix=f'PRAGMA secure_delete={mode};'
            yield trace('prefix-'+mode,[prefix+remove+count+read,read])
            yield trace('suffix-'+mode,[prefix+f'DELETE FROM t WHERE k>{n-3};'+count+read,read])
        yield trace('restart',[remove+count,'BEGIN;DELETE FROM t WHERE k=17;ROLLBACK;'+read,
            "BEGIN;UPDATE t SET label='new' WHERE k=16;COMMIT;"+read,read])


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
