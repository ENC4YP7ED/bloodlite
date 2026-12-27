#!/usr/bin/env python3
"""Exercise 512-byte schema roots that gain a second interior level."""
import argparse, json, tempfile
from pathlib import Path
from catalog_spill import run

def tables(start,stop,pad):
    return ''.join(f"CREATE TABLE t{i:03}(k INTEGER PRIMARY KEY,z TEXT DEFAULT '{'x'*pad}');" for i in range(start,stop+1))

def cases():
    # Keep every named root and child allocation of the setup intact.
    for mode in ('NONE','FULL','INCREMENTAL'):
        for pad,n in [(260,58),(260,59),(260,73),(260,74),(260,112),(900,75),(108,148)]:
            seed=f'PRAGMA page_size=512;PRAGMA auto_vacuum={mode};'+tables(1,n-1,pad)
            yield f'{mode}-{pad}-{n}',seed,[tables(n,n,pad),
                "INSERT INTO t001(k,z) VALUES(20,'ok');",
                "ALTER TABLE t005 RENAME TO new05;",
                "DROP TABLE t033;",
                "SELECT k,z FROM t001; SELECT count(*) FROM sqlite_schema;PRAGMA integrity_check;"]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        for name,seed,steps in cases():
            a.unlink(missing_ok=True)
            assert run(opt.oracle,a,seed)[0]==0
            b.write_bytes(a.read_bytes())
            result=dict(name=name,steps=len(steps),differences=[])
            for j,query in enumerate(steps):
                first=run(opt.oracle,a,query)
                second=run(opt.engine,b,query)
                assert first[0]==0,(query,first)
                error=''
                x=a.read_bytes()
                y=b.read_bytes()
                if x!=y:
                    at=next((k for k,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y)))
                    error=f'byte {at}: {x[at:at+6].hex()} vs {y[at:at+6].hex()}, bytes {len(x)}/{len(y)}'
                if first!=second:error='cli '+repr(second)[:100]
                if run(opt.oracle,b,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):error='integrity '+error
                if error:result['differences'].append([j,error])
            if result['differences']:print(name,[e[0] for e in result['differences']],result['differences'][0][1],flush=True)
            res.append(result)
    passed=sum(not r['differences'] for r in res)
    total=sum(r['steps']for r in res)
    matched=total-sum(len(r['differences']) for r in res)
    print(f'{passed}/{len(res)} traces, {matched}/{total} exact steps')
    if opt.report:opt.report.write_text(json.dumps(dict(passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
