#!/usr/bin/env python3
"""Known two-level parent overflow differences. Returns 1 while mismatches remain."""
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
    for n,width,k in [(103,272,103),(450,100,451),(450,180,897)]:
        with tempfile.TemporaryDirectory() as work:
            for step,sql in enumerate(scripts('tree',n,width,k,width),1):
                a,b=[run(exe,Path(work)/f'{i}.db',sql) for i,exe in enumerate(pair)]
                if a[0]!=int(step==4) or a[3] is None:
                    raise RuntimeError((n,width,k,step,a[:3]))
                x,y=a[3],b[3] or b''
                at=next((i for i,(l,r) in enumerate(zip(x,y)) if l!=r),min(len(x),len(y)))
                results.append(dict(rows=n,width=width,key=k,step=step,exact=a==b,
                                    offset=at if x!=y else None,size=[len(x),len(y)],
                                    expected=x[at:at+12].hex(),actual=y[at:at+12].hex(),
                                    reference=repr(a[:3]),engine=repr(b[:3])))
    errors=sum(not r['exact'] for r in results)
    print(f'{len(results)-errors}/{len(results)} exact steps, {errors} differences')
    for r in results:
        if not r['exact'] and r['step']==3:
            print(r['rows'],r['width'],r['key'],'offset',r['offset'],'size',r['size'])
    if args.report:
        args.report.write_text(json.dumps(results,indent=2)+'\n')
    return int(bool(errors))


if __name__=='__main__':
    raise SystemExit(main())
