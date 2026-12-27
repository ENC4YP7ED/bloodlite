#!/usr/bin/env python3
"""Extended successive DROP cases including schema tree collapse."""
import argparse, tempfile, json
from pathlib import Path
from catalog_vacuum import run, make_seed, compare

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        for mode in ('FULL','INCREMENTAL'):
            for n in [6,7,10,20,25,38]:
                for indexed in (False,True):
                    name=f'{mode}-{n}-{int(indexed)}'
                    a.unlink(missing_ok=True)
                    seed=make_seed(512,mode,n,0,indexed)
                    assert run(opt.oracle,a,seed)[0]==0
                    b.write_bytes(a.read_bytes())
                    result=dict(name=name,steps=0,differences=[])
                    for i in range(1,n):
                        q=f'DROP TABLE x{i:03};'
                        out=run(opt.oracle,a,q)
                        got=run(opt.engine,b,q)
                        result['steps']+=1
                        assert out[0]==0,out
                        diff=compare(a.read_bytes(),b.read_bytes())
                        if out!=got:diff='cli '+repr(got)
                        if run(opt.oracle,b,'pragma integrity_check;')!=(0,b'ok\n',b''):diff='integrity'
                        if diff:
                            result['differences'].append([i,diff])
                            break
                    print(name,result['differences'] or 'ok',flush=True)
                    res.append(result)
    passed=sum(not r['differences'] for r in res)
    total=sum(r['steps']for r in res)
    matched=total-sum(len(r['differences']) for r in res)
    print(f'{passed}/{len(res)} traces, {matched}/{total} checked steps, stopping each trace at its first difference')
    if opt.report:opt.report.write_text(json.dumps(dict(passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
