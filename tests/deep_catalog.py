"""Replay deep DDL and multiple-trunk allocation on fresh databases.
Each step launches a fresh process. Only this test opens its temporary files.
"""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path

def cases():
    for pagesize in (512, 1024):
        for vacuum in ('NONE', 'INCREMENTAL', 'FULL'):
            init = f'PRAGMA page_size={pagesize};PRAGMA auto_vacuum={vacuum};'
            table = "CREATE TABLE t%d(k INTEGER PRIMARY KEY, s TEXT DEFAULT '" + "z"*100 + "');"
            yield f'deep-{pagesize}-{vacuum}', [
                init+"BEGIN;"+''.join(table % i for i in range(300))+"COMMIT;",
                "BEGIN;"+''.join(f'DROP TABLE t{i};' for i in (0,1,2,3,7,10,14,18,19,22,25,29))+"COMMIT;",
                "CREATE TABLE fresh(id INTEGER PRIMARY KEY AUTOINCREMENT, a TEXT UNIQUE,b INTEGER UNIQUE);",
                "INSERT INTO fresh(a,b) VALUES('x',7),('y',8);SELECT * FROM fresh ORDER BY id;",
                "PRAGMA integrity_check;PRAGMA freelist_count;PRAGMA page_count;"]
            yield f'trunks-{pagesize}-{vacuum}', [
                init+"CREATE TABLE live(x);CREATE TABLE large(k INTEGER PRIMARY KEY, b BLOB);INSERT INTO large VALUES(1,zeroblob(150000));",
                "DROP TABLE large;PRAGMA freelist_count;",
                "CREATE TABLE fresh(a TEXT,b INTEGER,c TEXT UNIQUE,PRIMARY KEY(a,b)) WITHOUT ROWID;",
                "INSERT INTO fresh VALUES('a',1,'x'),('b',2,'y');SELECT * FROM fresh ORDER BY a,b;",
                "PRAGMA integrity_check;PRAGMA freelist_count;PRAGMA page_count;"]

def capture(cli,path,sql):
    run = subprocess.run([cli,str(path),sql],capture_output=True,timeout=60)
    data = path.read_bytes() if path.exists() else None
    return (run.stdout,run.stderr,run.returncode,data)

def summary(cap):
    out,err,code,data=cap
    return dict(stdout_hex=out.hex(),stderr_hex=err.hex(),status=code,
                length=None if data is None else len(data),
                sha256=None if data is None else hashlib.sha256(data).hexdigest())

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
