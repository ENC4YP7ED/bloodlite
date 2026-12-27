"""Additional table widths and freelist reuse after DROP and DELETE."""
from pathlib import Path
from itertools import product
import argparse, tempfile, json
from deep_catalog import capture, summary

def cases():
    for width,n,kind,mode,op in product((512,1024),(0,6,14),('pk','unique','wide'),('NONE','INCREMENTAL'),('drop','delete')):
        blob={512:128016,1024:518160}[width]
        first=''.join(f'create table t{i}(x);' for i in range(n))
        key='' if kind=='pk' else 'unique'
        text=key if kind!='wide' else "unique default '" + 'X'*(width+250) + "'"
        yield f'{width}-{n}-{kind}-{mode}-{op}', [
            f'pragma page_size={width};pragma auto_vacuum={mode};{first}create table large(b);insert into large values(zeroblob({blob}));',
            "DROP TABLE large;" if op=='drop' else "DELETE FROM large;",
            f"CREATE TABLE fresh(a TEXT,b INTEGER {key},c TEXT {text},PRIMARY KEY(a,b)) WITHOUT ROWID;",
            "insert into fresh values ('a',1,'x');", "pragma integrity_check;"]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('oracle',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('report',type=Path)
    args=parser.parse_args()
    audit=[]
    for name,steps in cases():
        with tempfile.TemporaryDirectory() as tmp:
            for i,sql in enumerate(steps,1):
                a,b=(capture(exe.resolve(),Path(tmp)/path,sql) for exe,path in
                     ((args.oracle,'oracle.db'),(args.bloodlite,'candidate.db')))
                if a[2] or a[1]:
                    raise RuntimeError((name,i,a[:3]))
                row=dict(case=name,step=i,exact=a==b,reference=summary(a),candidate=summary(b))
                if a!=b:
                    off=next((k for k,(x,y) in enumerate(zip(a[3] or b'',b[3] or b'')) if x!=y),None)
                    row['first_offset']=off
                    print(name,i,'streams',a[:3]==b[:3],'sizes',row['reference']['length'],row['candidate']['length'],'byte',off,'stderr',b[1][:70])
                audit.append(row)
    args.report.write_text(json.dumps(audit,indent=2)+'\n')
    print(sum(x['exact'] for x in audit),'of',len(audit),'steps exact')
    raise SystemExit(int(any(not x['exact'] for x in audit)))
if __name__=='__main__':
    main()
