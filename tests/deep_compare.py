#!/usr/bin/env python3
"""Compare whole b-tree images after sorted construction, reopen, and edits."""
from pathlib import Path
import argparse,json,subprocess,tempfile
from collections import Counter
from itertools import chain
def run(exe,path,sql):
    r=subprocess.run([exe,str(path)],input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return r.returncode,r.stdout,r.stderr
def row(i,size,kind):
    if kind=='table':return f"({i},zeroblob({size}))"
    return f"({i},'{i:06}"+'x'*size+"')"
def seed(width,count,style,size):
    special=' UNIQUE' if style=='unique' else ''
    index='CREATE INDEX i ON t(a);' if style in ('index','bulk') else ''
    rows=','.join(row(i,size,style) for i in range(1,count+1))
    return f"PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,a{special});"+(index if style=='index' else '')+f" INSERT INTO t VALUES{rows};"+(index if style=='bulk' else '')
def get(data,at,n=2):
    return int.from_bytes(data[at:at+n],'big')
def depth(data,width,root):
    level=1
    while data[(root-1)*width] in [2,5]:
        root=get(data,(root-1)*width+8,4)
        level+=1
        if level>32:raise ValueError('bad depth')
    return level
def cases():
    for width in [512]:
        for size in [30,110,200,300,460,600,860,1110]:
            for count in [65,90,160,310,720,1100]:
                if size<70 and count<310:continue
                yield width,count,'table',size
        for style in ['bulk','index','unique']:
            for size in [6,14,30,54,76,108,224]:
                for count in [20,64,100,230,520]:
                    if size<10 and count<100:continue
                    yield width,count,style,size
def diff(a,b,w):
    if a==b:return 'ok'
    pages=[(k//w+1) for k in range(0,max(len(a),len(b)),w) if a[k:k+w]!=b[k:k+w]]
    at=next((k for k in range(min(len(a),len(b))) if a[k]!=b[k]),min(len(a),len(b)))
    return f'{len(pages)}p@{pages[0]}+{at%w} {len(a)//w}/{len(b)//w} {a[at:at+6].hex()} {b[at:at+6].hex()}'



def wide():
    yield 512,5000,'table',300
    yield 512,4600,'table',860
    for width in [1024,2048]:
        for size in [width//4,width//2+10,width-50,width+230]:
            for n in [200,740]:
                yield width,n,'table',size
        for style in ['bulk','index','unique']:
            for size in [25,75,width//6,width//4+1]:
                for n in [150,340]:
                    yield width,n,style,size




def selections():
    for style in ('table','index','bulk','unique'):
        for count,size in ([(160,300),(310,110),(145,860),(420,600)] if style=='table' else [(100,54),(230,76),(230,224),(420,30)]):
            for op in ('append','extend','replace','delete','rewrite','shrink'):
                w=512
                target=count//3
                if op=='append':sql=f'INSERT INTO t VALUES {row(count+1,size,style)};'
                if op=='extend':sql='INSERT INTO t VALUES '+','.join(row(i,size,style)for i in range(count+1,count+21))+';'
                if op=='replace':sql=f'REPLACE INTO t VALUES {row(target,size,style)};'
                if op=='delete':sql=f'DELETE FROM t WHERE k={target};'
                if op=='rewrite':
                    value=f"zeroblob({size})" if style=='table' else "'"+f'{target:06}'+'b'*size+"'"
                    sql=f"UPDATE t SET a={value} WHERE k={target};"
                if op=='shrink':
                    value=f"zeroblob({size-3})" if style=='table' else "'"+f'{target:06}'+'b'*(size-3)+"'"
                    sql=f"UPDATE t SET a={value} WHERE k={target};"
                yield w,count,style,size,op,sql


def trials():
    for w,n,t,s in chain(cases(),wide()):
        yield w,n,t,s,'construct',seed(w,n,t,s)
    yield from selections()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    res=[]
    previous=None
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/'build.db'
        for w,n,t,s,op,sql in trials():
            path.unlink(missing_ok=True)
            edit=op!='construct'
            if edit:
                if previous!=(w,n,t,s):
                    assert run(args.oracle,path,seed(w,n,t,s))==(0,b'',b'')
                    start=path.read_bytes()
                    previous=(w,n,t,s)
                path.write_bytes(start)
            out=run(args.oracle,path,sql)
            assert out[0]==0,out
            a=path.read_bytes()
            tree=depth(a,w,2)
            idx=0
            if t!='table':
                root=int(run(args.oracle,path,"SELECT rootpage FROM sqlite_schema WHERE type='index';")[1])
                idx=depth(a,w,root)
            query="SELECT k,hex(a) FROM t ORDER BY k;" if edit else "SELECT count(*) FROM t;"
            expected=run(args.oracle,path,query)
            assert expected[0]==0
            path.unlink()
            if edit:path.write_bytes(start)
            got=run(args.engine,path,sql)
            b=path.read_bytes() if path.exists() else b''
            msg=diff(a,b,w)
            if got!=out:msg='cli '+repr(got[2][:100])
            elif run(args.oracle,path,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):msg='integrity'
            elif run(args.engine,path,query)!=expected:msg='reopen'
            result=dict(page_size=w,count=n,style=t,size=s,op=op,table_depth=tree,index_depth=idx,status=msg)
            res.append(result)
            if msg!='ok':print(result,flush=True)
    total=len(res)
    matched=sum(r['status']=='ok' for r in res)
    groups=Counter(r['op'] for r in res)
    print(f'{matched}/{total} whole-file, CLI, integrity and reopen checks passed')
    print(', '.join(f'{v} {k}' for k,v in groups.items()))
    if args.report:
        args.report.write_text(json.dumps(dict(total=total,passed=matched,cases=res),indent=2)+'\n')
    return int(matched!=total)
if __name__=='__main__':raise SystemExit(main())
