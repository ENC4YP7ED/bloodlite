#!/usr/bin/env python3
"""Independent raw-page auto-vacuum checks for sqlite_schema spanning multiple leaves."""
import argparse, collections, json, subprocess, tempfile
from pathlib import Path

def run(exe,path,sql):
    p=subprocess.run([exe,str(path)],input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return p.returncode,p.stdout,p.stderr

def make_seed(size,mode,n,width,indexed):
    sql=[f'PRAGMA page_size={size};PRAGMA auto_vacuum={mode};']
    for i in range(1,n+1):
        col='item_'+('z'*width)
        sql.append(f'CREATE TABLE x{i:03}(k INTEGER PRIMARY KEY,{col} TEXT);')
        if indexed:sql.append(f'CREATE INDEX y{i:03} ON x{i:03}({col});')
    sql.append(f"INSERT INTO x{n:03} VALUES(7,'keep');")
    return ''.join(sql)

def fixtures():
    for width,n,pad in [(512,10,0),(512,25,8),(512,31,42),(1024,40,12),(4096,74,14)]:
        for mode in ('FULL','INCREMENTAL'):
            for indexed in (False,True):
                sql=make_seed(width,mode,n,pad,indexed)
                for k in [1,n//2,n-1]:
                    variants=['TABLE x','INDEX y'] if indexed else ['TABLE x']
                    for kind in variants:
                        tag=f'{width}-{mode}-{n}-{pad}-{int(indexed)}-{kind[0]}{k}'
                        yield tag,sql,[f'DROP {kind}{k:03};',f"SELECT name,rootpage FROM sqlite_schema ORDER BY rowid; SELECT * FROM x{n:03}; PRAGMA freelist_count;PRAGMA page_count;",'PRAGMA incremental_vacuum;','PRAGMA integrity_check;']

def compare(a,b):
    if a==b:return ''
    p=next((k for k,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    return f'byte {p}: {a[p:p+8].hex()} vs {b[p:p+8].hex()}, bytes {len(a)}/{len(b)}'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    parser.add_argument('--check-create',action='store_true')
    parser.add_argument('--case',default='')
    opt=parser.parse_args()
    res=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+'.db') for x in ('oracle','blood')]
        previous=''
        for name,sql,steps in fixtures():
            if opt.case not in name:continue
            if sql!=previous:
                a.unlink(missing_ok=True)
                first=run(opt.oracle,a,sql)
                assert first[0]==0,first
                seed=a.read_bytes()
                assert seed[100]==5,'fixture must have a multi-page catalog'
                previous=sql
                if opt.check_create:
                    b.unlink(missing_ok=True)
                    second=run(opt.engine,b,sql)
                    error=compare(seed,b.read_bytes()) if first==second else repr(second)[:120]
                    if run(opt.oracle,b,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):error='integrity'
                    res.append(dict(name='create-'+name,steps=1,differences=[[0,error]] if error else []))
                    print('create',name,error or 'ok',flush=True)
            a.write_bytes(seed)
            b.write_bytes(seed)
            result=dict(name=name,steps=len(steps),differences=[])
            for j,query in enumerate(steps):
                first=run(opt.oracle,a,query)
                second=run(opt.engine,b,query)
                assert first[0]==0,(query,first)
                error=compare(a.read_bytes(),b.read_bytes())
                if first!=second:error='cli '+repr(second)[:110]+' expected '+repr(first)[:70]
                if run(opt.oracle,b,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):error='integrity'
                if error:result['differences'].append([j,error])
            if result['differences']:print(name,result['differences'][0],flush=True)
            res.append(result)
    passed=sum(not r['differences'] for r in res)
    total=sum(r['steps']for r in res)
    matched=total-sum(len(r['differences']) for r in res)
    print(f'{passed}/{len(res)} traces, {matched}/{total} exact steps')
    if opt.report:opt.report.write_text(json.dumps(dict(passed=passed,total=len(res),steps=total,matched=matched,cases=res),indent=2)+'\n')
    return int(passed!=len(res))
if __name__=='__main__':raise SystemExit(main())
