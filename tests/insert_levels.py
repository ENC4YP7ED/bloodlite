#!/usr/bin/env python3
"""Compare stored page splits beneath interior branches, secondary indexes and pointer maps."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def cases(stress):
    # At 512 bytes, these payload widths yield different sibling counts
    # and different numbers of interior levels under the table root.
    plain = [(320,100),(200,180),(250,180),(1600,10)]
    shallow = [(137,10),(150,100)]
    keys = ('left','middle','negative') if not stress else ('quarter','right','large')
    for layout in ('tree','peer','index','both','full','incremental'):
        sizes = plain if layout=='tree' else shallow
        for n,width in sizes:
            for position in keys:
                k = dict(left=3, middle=n//2*2+1,negative=-31,quarter=n//4*2+1,right=n*2-3,large=3)[position]
                length = width if position!='large' else 1120
                yield layout,n,width,k,length


def scripts(layout,n,width,key,length):
    sql='PRAGMA page_size=512;'
    if layout in ('full','incremental'):
        sql+=f'PRAGMA auto_vacuum={layout};'
    if layout in ('peer','both'):
        sql+="CREATE TABLE peer(v TEXT);INSERT INTO peer VALUES('untouched');"
    sql+='CREATE TABLE t(k INTEGER PRIMARY KEY,p INTEGER,label TEXT);'
    if layout in ('index','both'):
        sql+='CREATE INDEX lookup ON t(p);'
    label='q'*width
    yield sql+'BEGIN;'+''.join(f"INSERT INTO t VALUES({2*i},{i},'{label}');" for i in range(1,n+1))+'COMMIT;'
    insert=f"INSERT INTO t VALUES({key},2048,'{'x'*length}');"
    read=f"SELECT k,p,length(label) FROM t WHERE k={key};"
    yield 'BEGIN;'+insert+read+'ROLLBACK;'
    yield 'BEGIN;'+insert+'COMMIT;'
    yield insert
    yield read+'SELECT count(*),sum(p) FROM t;PRAGMA integrity_check;'


def run(exe,path,sql):
    r=subprocess.run([exe,path],input=(sql+'\n').encode(),capture_output=True,timeout=30)
    return r.returncode,r.stdout,r.stderr,path.read_bytes() if path.exists() else None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle',type=Path)
    parser.add_argument('engine',type=Path)
    parser.add_argument('--stress',action='store_true')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    pair=args.oracle.resolve(),args.engine.resolve()
    if pair[0].samefile(pair[1]):
        parser.error('two independent executables required')
    total=checked=0
    failed=[]
    for spec in cases(args.stress):
        total+=1
        with tempfile.TemporaryDirectory() as work:
            for step,sql in enumerate(scripts(*spec),1):
                checked+=1
                a,b=[run(exe,Path(work)/f'{i}.db',sql) for i,exe in enumerate(pair)]
                if a[0]!=int(step==4) or a[3] is None:
                    raise RuntimeError((spec,step,a[:3]))
                if a!=b:
                    x,y=a[3],b[3] or b''
                    at=next((k for k,(m,n) in enumerate(zip(x,y)) if m!=n),min(len(x),len(y)))
                    failed.append(dict(spec=spec,step=step,offset=at if x!=y else None,
                                       size=[len(x),len(y)],expected=x[at:at+12].hex(),
                                       actual=y[at:at+12].hex(),reference=repr(a[:3]),engine=repr(b[:3])))
                    print(spec,step,at,repr(b[2][:75]))
                    break
            else:
                result=run(pair[0],Path(work)/'1.db','PRAGMA integrity_check;')
                if result!=(0,b'ok\n',b'',b[3]):
                    raise RuntimeError((spec,'oracle reopen',result[:3]))
    print(f'{total-len(failed)}/{total} histories, {checked-len(failed)}/{checked} exact steps')
    if args.report:
        args.report.write_text(json.dumps(dict(histories=total,steps=checked,failures=failed),indent=2)+'\n')
    return int(bool(failed))


if __name__=='__main__':
    raise SystemExit(main())
