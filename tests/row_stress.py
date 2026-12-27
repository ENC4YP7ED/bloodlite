#!/usr/bin/env python3
"""Replay independently seeded storage edits in SQLite, v4.1 and the current CLI."""
from pathlib import Path
import tempfile,subprocess,sys,json,collections,argparse

def run(exe,path,sql):
    r=subprocess.run([exe,str(path),sql],capture_output=True,timeout=30)
    return r.returncode,r.stdout,r.stderr

def seed(width,count,style,fragmented):
    special=' UNIQUE' if style in ('unique','multi') else ''
    index='CREATE INDEX i ON t(a);' if style=='index' else ''
    if style=='multi':index='CREATE INDEX j ON t(b,a);'
    rows=','.join(f"({i},'v{i:03}','{'x'*(5+i%13)}')" for i in range(1,count+1))
    sql=f"PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT{special},b TEXT);{index} INSERT INTO t VALUES{rows};"
    if fragmented:sql+="DELETE FROM t WHERE k%5=0; UPDATE t SET b='x' WHERE k%4=0;"
    return sql

def cases():
    for width,count in [(4096,18),(512,12),(512,35)]:
        for style in ['table','index','unique','multi']:
            for frag in [False,True]:
                initial=seed(width,count,style,frag)
                prefix=f"{width}-{count}-{style}-{int(frag)}"
                yield prefix+'-alias-only',initial,'DELETE FROM t AS q;'
                yield prefix+'-alias-filter',initial,'DELETE FROM t AS q WHERE 1;'
                for mode in ['OFF','ON','FAST']:
                    for key,body in [('where1','WHERE 1'),('range','WHERE k>0'),('return','RETURNING k'),('all','')]:
                        sql=f"PRAGMA secure_delete={mode};DELETE FROM t {body};"
                        yield prefix+'-'+key+'-'+mode,initial,sql
                for j,parts in enumerate([
                    [(1,'a','tiny'),(3,'b','broad text xxxxx'),(7,'c','C')],
                    [(88,'a','first'),(1,'b','b'),(88,'c','c')],
                    [(99,'a','a'),(99,'b','second row'),(99,'c','last')],
                    [(3,'z','zz'),(3,'z','yy'),(3,'z','more')],
                    [(103,'v003','a'),(104,'v001','b'),(107,'v007','c')],
                    [(99,'same','AAA'),(100,'same','B'),(101,'same','CC')],
                    [(1,'v003','a'),(3,'v001','b'),(7,'v003','c')],
                    [(9,'a','a'*40),(2,'b','b'*40),(11,'a','c'*40)],
                ]):
                    values=','.join(f"({k},'{a}','{b}')" for k,a,b in parts)
                    yield prefix+f'-replace-{j}',initial,'REPLACE INTO t VALUES '+values+';'
                yield prefix+'-recycle',initial,"DELETE FROM t WHERE k IS NOT NULL; INSERT INTO t VALUES(301,'new','payload'); CREATE TABLE z(c);"
    for width in [512,1024,4096]:
        for free in [0,2,7,30,125]:
            setup=f"PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,a);"
            if free:setup+=f"INSERT INTO t VALUES(1,zeroblob({(width-4)*free}));DELETE FROM t;"
            for ident,values in enumerate(["(1,zeroblob(6000)),(1,'x')","(1,'x'),(1,zeroblob(6000)),(1,'y')","(1,zeroblob(6000)),(1,'x'),(1,'y')","(1,zeroblob(6000)),(1,zeroblob(7000)),(1,'y')"]):
                yield f"stage-{width}-{free}-{ident}",setup,"REPLACE INTO t VALUES "+values+";"
    for width in [512,1024,4096]:
        for ident,values in enumerate(["(1,zeroblob(6000)),(1,'x')","(1,'x'),(1,zeroblob(6000))","(1,zeroblob(12000)),(1,zeroblob(6000))","(1,zeroblob(12000)),(2,zeroblob(7000)),(1,'x')"]):
            setup=f"PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,a);"
            yield f"overflow-{width}-{ident}",setup,"REPLACE INTO t VALUES "+values+";"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('reference',type=Path)
    parser.add_argument('--baseline',type=Path,help='optional earlier CLI for regression counts')
    parser.add_argument('subject',type=Path)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--case',default='')
    args=parser.parse_args()
    engines=[str(p.resolve()) for p in (args.reference,args.baseline,args.subject) if p is not None]
    results=[]
    with tempfile.TemporaryDirectory() as work:
        paths=[Path(work)/f'p{i}.db' for i in range(3)]
        previous=''
        for name,initial,edit in cases():
            if args.case not in name:continue
            if initial!=previous:
                paths[0].unlink(missing_ok=True)
                init=run(engines[0],paths[0],initial)
                assert init[0]==0,init
                seed_image=paths[0].read_bytes()
                previous=initial
            verdict=[]
            for j,(exe,p) in enumerate(zip(engines,paths)):
                p.write_bytes(seed_image)
                cli=run(exe,p,edit)
                data=p.read_bytes()
                if j==0:
                    expected=data
                    output=cli
                    assert output[0]==0,(name,output)
                    continue
                integrity=run(engines[0],p,"PRAGMA integrity_check;")
                if cli!=output:verdict.append('error '+repr(cli[2][:100]))
                elif integrity!=(0,b"ok\n",b""):verdict.append('integrity '+repr(integrity)[:100])
                elif data==expected:verdict.append('ok')
                else:
                    at=next((i for i,t in enumerate(zip(expected,data)) if t[0]!=t[1]),min(len(expected),len(data)))
                    verdict.append(f"byte {at}: {expected[at:at+6].hex()} {data[at:at+6].hex()} sizes {len(expected)} {len(data)}")
            if not args.baseline:verdict.insert(0,"untested")
            results.append((name,*verdict))
    print(sum(x[2]=='ok' for x in results),'of',len(results),'exact images and CLI results')
    for label,idx in [('baseline',1),('current',2)]:
        if label=="baseline" and not args.baseline:continue
        print(label,collections.Counter(x[idx].split(' ')[0] for x in results))
    print('regressions',[x for x in results if x[1]=='ok' and x[2]!='ok'][:10])
    print('current errors',[x for x in results if x[2].startswith(('error','integrity'))][:10])
    if args.report:args.report.write_text(json.dumps(results,indent=2))
    return int(not results or any(x[2]!='ok' for x in results))
if __name__=="__main__":sys.exit(main())
