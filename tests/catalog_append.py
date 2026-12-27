#!/usr/bin/env python3
"""Compare 512-byte schema append histories and transitions in separator widths."""
import argparse, json, subprocess, tempfile
from pathlib import Path

def run(exe,path,sql):
    p=subprocess.run([exe,path],input=(sql+'\n').encode(),capture_output=True,timeout=90)
    return p.returncode,p.stdout,p.stderr

def create(i,pad):
    return f"CREATE TABLE t{i:03}(k INTEGER PRIMARY KEY,z TEXT DEFAULT '{'x'*pad}');"

def fixtures():
    initial='PRAGMA page_size=512;'
    # Reopen both files at every CREATE. No reference seed or repair.
    yield 'continuous-220','',[initial+create(1,50)]+[create(i,50) for i in range(2,221)]
    for mode in ('NONE','FULL','INCREMENTAL'):
        for pad,n in [(50,97),(50,129),(50,171),(50,220),(47,221),(52,218),(76,205)]:
            seed=initial+f'PRAGMA auto_vacuum={mode};'+''.join(create(i,pad) for i in range(1,n))
            yield f'{mode}-{pad}-{n}',seed,[create(n,pad),
                "INSERT INTO t001(k,z) VALUES(3,'keep');",
                "ALTER TABLE t005 RENAME TO new05;",
                create(n+1,pad),
                "SELECT k,z FROM t001; SELECT count(*) FROM sqlite_schema;PRAGMA integrity_check;"]

def stress():
    # Keep destructive operations in isolated files and begin each one
    # from a separately generated reference catalog.
    for mode in ('NONE','FULL','INCREMENTAL'):
        for pad,n in [(50,220),(900,133)]:
            seed=f'PRAGMA page_size=512;PRAGMA auto_vacuum={mode};'+''.join(create(i,pad) for i in range(1,n+1))
            for op,steps in [
                ('reuse',["DROP TABLE t033;",create(n+1,pad)]),
                ('index',["CREATE INDEX zi ON t050(z);","DROP INDEX zi;"]),
                ('unique',["CREATE TABLE uq(x TEXT UNIQUE, y INTEGER UNIQUE);","INSERT INTO uq VALUES('ok',1);"])
            ]:
                yield f'{mode}-{pad}-{n}-{op}',seed,steps

def roots():
    # Probe table/index root allocation at root-page and rowid width
    # transitions. Reopen after every mutation, including the first
    # INSERT, which can hide stale bytes in an empty index page.
    for mode in ('NONE','FULL','INCREMENTAL'):
        for pad,n in [(899,125),(900,128),(901,134),(900,146)]:
            seed=f'PRAGMA page_size=512;PRAGMA auto_vacuum={mode};'+''.join(create(i,pad) for i in range(1,n+1))
            for op,steps in [
                ('reuse',["DROP TABLE t037;",create(n+1,pad),"INSERT INTO t001(k,z) VALUES(3,'keep');"]),
                ('unique',["CREATE TABLE uq(x TEXT UNIQUE, y INTEGER UNIQUE,z BLOB UNIQUE);",
                    "INSERT INTO uq VALUES('ok',1,x'12');","SELECT x,y,hex(z) FROM uq;"])
            ]:
                yield f'{mode}-{pad}-{n}-{op}',seed,steps

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    parser.add_argument('--case',default='')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--roots',action='store_true',help='Probe width changes and three implicit indexes')
    modes.add_argument('--stress',action='store_true',help='Probe catalog reuse and implicit and explicit indexes separately')
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        for name,seed,steps in (roots() if opt.roots else stress() if opt.stress else fixtures()):
            if opt.case not in name:continue
            for file in (a,b):file.unlink(missing_ok=True)
            if seed:
                assert run(opt.oracle,a,seed)[0]==0
                b.write_bytes(a.read_bytes())
            result=dict(name=name,steps=len(steps),differences=[])
            for j,query in enumerate(steps):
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
                if error:result['differences'].append([j+1,error])
            if result['differences']:print(name,[e[0] for e in result['differences']][:8],result['differences'][0][1],flush=True)
            res.append(result)
    if not res:parser.error('no matching cases')
    passed=sum(not r['differences'] for r in res)
    total=sum(r['steps']for r in res)
    matched=total-sum(len(r['differences']) for r in res)
    print(f'{passed}/{len(res)} traces, {matched}/{total} exact steps')
    if opt.report:opt.report.write_text(json.dumps(dict(passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
