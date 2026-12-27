#!/usr/bin/env python3
"""Long sqlite_schema record compatibility, reopen both databases at every step."""
import argparse, json, subprocess, tempfile
from pathlib import Path

def run(exe,path,sql):
    p=subprocess.run([exe,path],input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return p.returncode,p.stdout,p.stderr

def cases():
    for width,pad in [(512,520),(512,900),(512,1020),(512,1490),(1024,1800),(4096,4400)]:
        for mode in ('NONE','FULL','INCREMENTAL'):
            for depth in (0,10):
                setup=f'PRAGMA page_size={width};PRAGMA auto_vacuum={mode};'
                setup+=''.join(f'CREATE TABLE y{n:02}(v TEXT,q INTEGER);' for n in range(depth))
                yield f'{width}-{pad}-{mode}-{depth}',[
                    setup+f"CREATE TABLE wide(k INTEGER PRIMARY KEY,x TEXT DEFAULT '{'z'*pad}');",
                    "INSERT INTO wide(k,x) VALUES(3,'ok');",
                    "SELECT k,x FROM wide;PRAGMA integrity_check;",
                    "CREATE TABLE short(a);",
                    "ALTER TABLE wide ADD COLUMN e INTEGER DEFAULT 4;",
                    "ALTER TABLE wide RENAME TO fresh;",
                    "DROP TABLE short;",
                    "DROP TABLE fresh;",
                    "CREATE TABLE reused(z);"
                ]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    parser.add_argument('--case',default='')
    parser.add_argument('--reseed',action='store_true',help='Start each step with an exact copy of the preceding reference image')
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        for name,steps in cases():
            if opt.case not in name:continue
            for file in [a,b]:file.unlink(missing_ok=True)
            result=dict(name=name,steps=len(steps),differences=[])
            for j,query in enumerate(steps):
                if opt.reseed and a.exists():b.write_bytes(a.read_bytes())
                first=run(opt.oracle,a,query)
                second=run(opt.engine,b,query)
                assert first[0]==0,(query,first)
                error=''
                x=a.read_bytes()
                y=b.read_bytes() if b.exists() else b''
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
    if opt.report:opt.report.write_text(json.dumps(dict(reseed=opt.reseed,passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
