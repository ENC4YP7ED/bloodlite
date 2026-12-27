#!/usr/bin/env python3
"""Check page recycling, trunk order, reopened content and entire database images."""
import os,subprocess,sys,tempfile
from pathlib import Path

def run(exe,path,sql):
    r=subprocess.run([exe,str(path),sql],capture_output=True,timeout=60)
    return r.returncode,r.stdout,r.stderr
def check(folder,name,steps):
    a=folder/(name+'a.db')
    b=folder/(name+'b.db')
    for k,query in enumerate(steps):
        l,r=run(reference,a,query),run(subject,b,query)
        if l!=r or l[0]!=0:
            print(name,k,"CLI",l,r);return False
        x,y=a.read_bytes(),b.read_bytes()
        z=run(reference,b,"pragma integrity_check;")
        if z!=(0,b"ok\n",b""):
            print(name,k,"integrity",z);return False
        hdr="PRAGMA page_count; PRAGMA freelist_count; SELECT name,rootpage FROM sqlite_schema ORDER BY rowid;"
        if run(reference,a,hdr)!=run(subject,b,hdr):
            print(name,k,"headers",run(reference,a,hdr),run(subject,b,hdr));return False
        if x!=y:
            idx=next((i for i,t in enumerate(zip(x,y)) if t[0]!=t[1]),min(len(x),len(y)))
            print(name,k,"byte",idx,len(x),len(y),x[idx:idx+12].hex(),y[idx:idx+12].hex());return False
    return True
def cases():
    for width,n in [(512,48),(1024,65),(4096,160)]:
        start=f"PRAGMA page_size={width}; CREATE TABLE t(a INTEGER PRIMARY KEY, b TEXT);"
        insert="INSERT INTO t VALUES "+",".join(f"({i},'{'x'*25}')" for i in range(1,n+1))+";"
        index="CREATE INDEX idx ON t(b);"
        query="SELECT count(*) FROM t; PRAGMA freelist_count;"
        for hasIndex in [False,True]:
            seed=[start,insert]+([index] if hasIndex else [])
            for secure in ["OFF","ON","FAST"]:
                delete=f"PRAGMA secure_delete={secure}; DELETE FROM t; "+query
                yield f"clear-{width}-{hasIndex}-{secure}",seed+[delete,query,"INSERT INTO t VALUES(1,'ok');",query,"CREATE TABLE r(a);","CREATE TABLE s(a);"]
            yield f"drop-{width}-{hasIndex}",seed+["DROP TABLE t;","CREATE TABLE r(a);","CREATE TABLE s(a);"]
            yield f"grow-{width}-{hasIndex}",seed+["DELETE FROM t;",insert,query]
            yield f"rollback-{width}-{hasIndex}",seed+["BEGIN; DELETE FROM t; "+query+"ROLLBACK;",query]
if __name__=="__main__":
    reference,subject=(str(Path(i).resolve()) for i in sys.argv[1:3])
    with tempfile.TemporaryDirectory() as folder:
        passed=[check(Path(folder),name,steps) for name,steps in cases()]
    print(sum(passed),"/",len(passed),"traces exact")
    sys.exit(int(not all(passed)))
