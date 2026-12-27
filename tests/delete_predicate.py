#!/usr/bin/env python3
"""Check rowid predicate deletes, rollback and transaction images on restart."""
import argparse, json, subprocess, tempfile
from pathlib import Path


def cases():
    status='SELECT changes(),total_changes(),last_insert_rowid();'
    read='SELECT count(*),sum(k),sum(points) FROM t;PRAGMA integrity_check;'
    for width,n in ((512,18),(1024,180),(4096,1000)):
        rows=','.join(f"({k},{k%20},{k*37%1009},'item-{k:06}')" for k in range(1,n+1))
        seed=f'PRAGMA page_size={width};CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);INSERT INTO t VALUES '+rows+';'
        high={512:7,1024:18,4096:100}[width]
        for mode in ('OFF','ON','FAST'):
            prefix=f'PRAGMA secure_delete={mode};'
            delete=f'DELETE FROM t WHERE k<={high};'
            steps=[
                'BEGIN;'+delete+'ROLLBACK;'+read,
                'BEGIN;'+delete+status+'SAVEPOINT s;DELETE FROM t WHERE k='+str(high+1)+';ROLLBACK TO s;RELEASE s;COMMIT;'+status+read,
                'DELETE FROM t WHERE k=0;'+status+read,
                'DELETE FROM t WHERE k='+str(high+2)+';'+status+read,
                'SAVEPOINT s;DELETE FROM t WHERE k>1;ROLLBACK TO s;RELEASE s;'+status+read,
                'BEGIN;DELETE FROM t WHERE k>=1;ROLLBACK;'+status+read,
                'PRAGMA query_only=ON;DELETE FROM t WHERE k>3;',
                'DELETE FROM t WHERE k<0 RETURNING k;'+status+read]
            yield f'{width}-{mode}-commit',seed,[prefix+s for s in steps]
            for op,pivot in [('=',3),('>=',n-1),('>',n-1),('<',high),('<=',high),('==',n)]:
                yield f'{width}-{mode}-{op}',seed,[prefix+f'DELETE FROM t WHERE k{op}{pivot};'+status+read,read]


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
