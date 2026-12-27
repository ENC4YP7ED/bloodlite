#!/usr/bin/env python3
"""Compare backup commands, VACUUM INTO, raw outputs and reopened copies."""
import argparse, json, subprocess, tempfile
from pathlib import Path

def run(exe, wd, sql, db='main.db'):
    p=subprocess.run([exe,db],input=(sql+'\n').encode(),cwd=wd,timeout=30,capture_output=True)
    return p.returncode,p.stdout,p.stderr

def images(wd):
    return {p.name:p.read_bytes() for p in wd.iterdir() if p.is_file()}

def cases():
    simple="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
    for label,sql in [
        ('empty',''),('pk',simple),('two',simple+'CREATE TABLE z(a);PRAGMA user_version=11;PRAGMA application_id=35;'),
        ('deleted',"CREATE TABLE t(a);INSERT INTO t(rowid,a) VALUES(3,1),(4,2),(5,5);DELETE FROM t WHERE rowid=4;"),
        ('freelist','CREATE TABLE t(a);CREATE TABLE s(x);INSERT INTO s VALUES(zeroblob(16000));DROP TABLE s;'),
        ('empty-schema','CREATE TABLE t(k);DROP TABLE t;'),
        ('wal','PRAGMA journal_mode=WAL;'+simple),
        ('small','PRAGMA page_size=512;'+simple),
        ('utf16',"PRAGMA encoding='UTF-16be';"+simple),
        ('full','PRAGMA auto_vacuum=FULL;'+simple),
        ('incremental','PRAGMA auto_vacuum=INCREMENTAL;'+simple),
        ('unique',"CREATE TABLE t(a UNIQUE,b);INSERT INTO t VALUES(5,'a'),(1,'b');"),
        ('index',simple+'CREATE INDEX j ON t(b DESC);'),
        ('large','PRAGMA page_size=1024;CREATE TABLE t(a);INSERT INTO t VALUES(zeroblob(8400));')
    ]:
        for tag,cmd in [('backup',".backup 'new copy.db'"),('save','.save main "new copy.db"'),('vacuum',"VACUUM main INTO 'new copy.db';")]:
            yield label+'-'+tag,sql,cmd
    for name,q in [('multiple',".backup a.db\nINSERT INTO t VALUES(12,'add',9);\n.save b.db\nVACUUM INTO 'c.db';"),
                   ('expression',"VACUUM INTO 'new'||'.db';"),
                   ('tx',"BEGIN;VACUUM INTO 'copy.db';"),
                   ('null',"VACUUM INTO NULL;"),('number',"VACUUM INTO 4;"),
                   ('duplicate',"VACUUM INTO 'a.db';VACUUM INTO 'a.db';"),
                   ('missing','.save'), ('unknown','.backup unknown a.db'),
                   ('args','.backup a b c'),
                   ('attached',"ATTACH 'aux.db' AS aux;CREATE TABLE aux.yy(x);INSERT INTO aux.yy VALUES(9);\n.backup aux a.db\nVACUUM aux INTO 'b.db';")]:
        yield name,simple,q

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle',type=Path)
    parser.add_argument('engine',type=Path)
    parser.add_argument('--report',type=Path)
    a=parser.parse_args()
    oracle,engine=a.oracle.resolve(),a.engine.resolve()
    reports=[]
    for name,seed,cmd in cases():
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            x,y=Path(l),Path(r)
            if seed:assert run(oracle,x,seed)[0]==0
            else:(x/'main.db').write_bytes(b'')
            (y/'main.db').write_bytes((x/'main.db').read_bytes())
            expected,got=run(oracle,x,cmd),run(engine,y,cmd)
            left,right=images(x),images(y)
            dif=[]
            if expected!=got:dif.append(f'CLI expected {expected!r}, got {got!r}')
            for f in sorted(set(left)|set(right)):
                if left.get(f)!=right.get(f):
                    u,v=left.get(f,b''),right.get(f,b'')
                    at=next((k for k,(i,j) in enumerate(zip(u,v)) if i!=j),min(len(u),len(v)))
                    dif.append(f'{f} byte {at}: {u[at:at+6].hex()} vs {v[at:at+6].hex()}')
                if f in right and f!='main.db' and f.endswith('.db'):
                    q='PRAGMA integrity_check;SELECT type,name,rootpage FROM sqlite_schema ORDER BY rowid;'
                    ref=run(oracle,y,q,f)
                    if ref[0] or not ref[1].startswith(b'ok\n') or run(engine,y,q,f)!=ref:dif.append(f'integrity or reopen: {f}')
            if dif:print(name,dif,flush=True)
            reports.append(dict(name=name,differences=dif))
    # Safety differs intentionally from the reference shell. Never test
    # overwriting a user's data or use an existing file outside this tempdir.
    for cmd in ['.backup copy.db','.save copy.db',"VACUUM INTO 'copy.db';"]:
        for label,files in [('empty',{'copy.db':b''}),('existing',{'copy.db':b'retain'}),('sidecar',{'copy.db-wal':b'keep'})]:
            with tempfile.TemporaryDirectory() as wd:
                p=Path(wd)
                assert run(oracle,p,'CREATE TABLE t(x);')[0]==0
                for path,data in files.items():(p/path).write_bytes(data)
                before=images(p)
                rc=run(engine,p,cmd)[0]
                dif=[] if rc!=0 and before==images(p) else ['unsafe write or missing refusal']
                reports.append(dict(name='guard-'+label+'-'+cmd,differences=dif))
    passed=sum(not r['differences'] for r in reports)
    print(f'{passed}/{len(reports)} traces ({len(reports)-9} oracle, 9 safety guards)')
    if a.report:a.report.write_text(json.dumps(dict(total=len(reports),passed=passed,cases=reports),indent=2)+'\n')
    return int(passed!=len(reports))
if __name__=='__main__':raise SystemExit(main())
