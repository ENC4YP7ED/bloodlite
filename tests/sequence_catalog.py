#!/usr/bin/env python3
"""Check sqlite_sequence allocation after existing schema edits, including reopen."""
from pathlib import Path
import tempfile, argparse, itertools, json, subprocess

def histories():
    for width,vacuum,prior,keys in itertools.product((512,1024,4096),(0,1,2),range(5),range(3)):
        setup = f'PRAGMA page_size={width}; PRAGMA auto_vacuum={vacuum}; CREATE TABLE src(a,b);'
        if prior == 1: setup += 'CREATE INDEX ix ON src(a); CREATE INDEX iy ON src(b);'
        if prior == 2: setup += 'CREATE TABLE holder(k TEXT UNIQUE);'
        if prior == 3: setup += 'CREATE TABLE short(a,b); CREATE TABLE old(a,b,c,d,e); DROP TABLE short;'
        if prior == 4: setup += ''.join(f'CREATE TABLE prior{i}(key INT, value TEXT);' for i in range(10))
        columns = ('payload TEXT', 'payload TEXT UNIQUE', 'payload TEXT UNIQUE, y INT UNIQUE')[keys]
        ddl = f'CREATE TABLE generated(id INTEGER PRIMARY KEY AUTOINCREMENT, {columns});'
        yield (width,vacuum,prior,keys), [
            setup,
            ddl+'SELECT rowid, name, rootpage FROM sqlite_schema ORDER BY rowid;',
            "INSERT INTO generated(payload) VALUES('abc'),('def'); SELECT * FROM sqlite_sequence;",
            "BEGIN; INSERT INTO generated(payload) VALUES('rollback'); ROLLBACK; SELECT * FROM sqlite_sequence;",
            "DELETE FROM generated WHERE id=2; INSERT INTO generated(payload) VALUES('fresh'); SELECT * FROM generated;",
            "PRAGMA integrity_check;\n.dump --preserve-rowids"
        ]

def run(exe,db,sql):
    proc=subprocess.run([exe,db],input=(sql+'\n').encode(),capture_output=True,timeout=10)
    return proc.returncode,proc.stdout,proc.stderr,db.read_bytes() if db.exists() else b''

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    fails=[]
    count=trials=0
    for case,steps in histories():
        trials+=1
        with tempfile.TemporaryDirectory() as work:
            for i,sql in enumerate(steps):
                a,b=[run(exe.resolve(),Path(work)/f'{k}.db',sql) for k,exe in enumerate([args.sqlite,args.bloodlite])]
                count+=1
                if a[0]!=0 or a!=b:
                    p=next((k for k,(x,y) in enumerate(zip(a[3],b[3])) if x!=y),min(len(a[3]),len(b[3])))
                    fails.append(dict(case=case,step=i,offset=p,oracle=[a[0],repr(a[1][:80]),repr(a[2][:100]),a[3][p:p+16].hex()],candidate=[b[0],repr(b[1][:80]),repr(b[2][:100]),b[3][p:p+16].hex()]))
                    print(case,i,p,b[2][:80])
                    break
    print(f'{count-len(fails)} of {count} steps matched, {trials-len(fails)} of {trials} histories matched')
    if args.report:args.report.write_text(json.dumps(dict(histories=trials,steps=count,failures=fails),indent=2)+'\n')
    return int(bool(fails))

if __name__=='__main__':raise SystemExit(main())
