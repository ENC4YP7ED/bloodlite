#!/usr/bin/env python3
"""Exercise rowid insertion around root promotions and parent splits."""
import argparse
import json
from pathlib import Path
import tempfile

from insert_levels import run, scripts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle',type=Path)
    parser.add_argument('engine',type=Path)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    pair=args.oracle.resolve(),args.engine.resolve()
    if pair[0].samefile(pair[1]):
        parser.error('two independent executables required')
    results=[]
    # Five positions in each tree. The first 31 table sizes put a
    # single record on each leaf, exercising high fan-out at low cost.
    sizes=[(n,272) for n in (71,72,102,103,104,117,118,119,148,149,150,164,180,195,210,225,240,248,249,250,251,257,300,320,330,350,360,400,450,500,600)]
    sizes+=[(420,180),(450,100),(450,180),(180,180),(451,100),(412,100),(260,100)]
    for rows,width in sizes:
        with tempfile.TemporaryDirectory() as work:
            paths=Path(work)/'oracle.db',Path(work)/'engine.db'
            sql=next(scripts('tree',rows,width,3,width))
            a,b=[run(exe,path,sql) for exe,path in zip(pair,paths)]
            if a!=b or a[0]!=0 or a[3] is None:
                raise RuntimeError(('setup',rows,width,a[:3],b[:3]))
            for k in (2*rows-3,2*rows-23,2*rows-61,rows//2*2+1,3):
                for path in paths:
                    path.write_bytes(a[3])
                write=list(scripts('tree',rows,width,k,width))[2]
                for step,sql in enumerate([write,'SELECT count(*),sum(p) FROM t;PRAGMA integrity_check;'],1):
                    ref,actual=[run(exe,path,sql) for exe,path in zip(pair,paths)]
                    if ref[0]!=0 or ref[3] is None:
                        raise RuntimeError((rows,width,k,step,ref[:3]))
                    x,y=ref[3],actual[3] or b''
                    at=next((i for i,(l,r) in enumerate(zip(x,y)) if l!=r),min(len(x),len(y))) if x!=y else None
                    results.append(dict(rows=rows,width=width,key=k,step=step,exact=ref==actual,
                                        offset=at,size=[len(x),len(y)],streams=ref[:3]==actual[:3]))
    failed=[r for r in results if not r['exact']]
    errors=len({(r['rows'],r['width'],r['key']) for r in failed})
    count=len(sizes)*5
    print(f'{count-errors}/{count} insertions, {len(results)-len(failed)}/{len(results)} exact write and reopen steps')
    if args.report:
        args.report.write_text(json.dumps(results,indent=2)+'\n')
    return int(bool(failed))


if __name__=='__main__':
    raise SystemExit(main())
