#!/usr/bin/env python3
"""Compare the CLI, committed file, chain ownership and reopened content after each write."""
import argparse, json, subprocess, tempfile
from pathlib import Path

def blob(width,pages):
    return f"INSERT INTO t VALUES(zeroblob({pages*(width-4)}));"

def cases():
    for width in [512,1024,2048,4096]:
        group=width//4-7
        bounds=[group-1,group,group+1,group+2,group+14,2*group,2*group+1,2*group+3] if width<2048 else [group+1,group+3]
        create=f"PRAGMA page_size={width}; CREATE TABLE t(v);"
        for pages in bounds:
            seed=create+blob(width,pages)
            yield f"bound-{width}-{pages}",[seed,"DELETE FROM t;","CREATE TABLE u(x);","CREATE TABLE w(x);","DROP TABLE w;","DROP TABLE u;"]
        if width>1024:continue
        for mode in ["OFF","ON","FAST"]:
            secure=f"PRAGMA secure_delete={mode};"
            for extra in [1,2,9]:
                pages=2*group+extra
                seed=create+blob(width,pages)
                yield f"reuse-{width}-{mode}-{extra}",[seed,secure+"DELETE FROM t;",secure+"CREATE TABLE u(x);",secure+"CREATE TABLE w(x);",secure+"DROP TABLE w;",secure+"DROP TABLE u;"]
                yield f"rollback-{width}-{mode}-{extra}",[seed,secure+"BEGIN; DELETE FROM t; PRAGMA freelist_count; ROLLBACK;",secure+"DELETE FROM t; BEGIN; CREATE TABLE u(v); ROLLBACK;","PRAGMA freelist_count;"]
                yield f"refill-{width}-{mode}-{extra}",[seed,secure+"DELETE FROM t;",secure+blob(width,pages),"DELETE FROM t;","PRAGMA freelist_count;"]
        for pages in [group+1,group+7,2*group+3]:
            seed=create+blob(width,pages)
            for size in [2,group-1,group+2,pages+3]:
                yield f"partial-{width}-{pages}-{size}",[seed,"DELETE FROM t;",blob(width,size),"PRAGMA freelist_count;","DELETE FROM t;"]
        for mode in ["OFF","ON","FAST"]:
            secure=f"PRAGMA secure_delete={mode};"
            for extra in [1,9]:
                seed=create+f"INSERT INTO t VALUES(3),(zeroblob({(group+extra)*(width-4)})),(4);"
                if extra>1:seed+="CREATE TABLE later(z);"
                yield f"shrink-{width}-{mode}-{extra}",[seed,secure+"UPDATE t SET v=42 WHERE rowid=2;","SELECT * FROM t;",blob(width,group-1),"DELETE FROM t WHERE rowid=4;"]
                yield f"selective-{width}-{mode}-{extra}",[seed,secure+"DELETE FROM t WHERE rowid=2;","SELECT * FROM t;",blob(width,group-1),"DELETE FROM t WHERE rowid=4;"]
        yield f"several-{width}",[create+blob(width,group-2),"CREATE TABLE u(v);",f"INSERT INTO u VALUES(zeroblob({(group+7)*(width-4)}));","DELETE FROM t;","DELETE FROM u;","CREATE TABLE r(a);"]
        yield f"vacuum-{width}",[create+blob(width,group*2+10),"DELETE FROM t;","VACUUM;"]
        yield f"drop-{width}",[create+blob(width,group*2+10),"DROP TABLE t;","CREATE TABLE r(a);"]
        yield f"reopen-{width}",[create+blob(width,group*2+10),"DELETE FROM t;",blob(width,group+2),"PRAGMA user_version=9;","CREATE TABLE y(q);","DELETE FROM t;"]

def command(executable,path,sql):
    r=subprocess.run([str(executable),str(path),sql],capture_output=True,timeout=60)
    return r.returncode,r.stdout,r.stderr

def inspect(data):
    word=lambda at:int.from_bytes(data[at:at+4],"big")
    width=int.from_bytes(data[16:18],"big")
    if width==1:width=65536
    used=set()
    trunk=word(32)
    groups=[]
    while trunk:
        assert trunk not in used and 1<trunk<=len(data)//width
        used.add(trunk)
        start=(trunk-1)*width
        count=word(start+4)
        assert count<=width//4-2
        for i in range(count):
            page=word(start+8+4*i)
            assert page not in used and 1<page<=len(data)//width
            used.add(page)
        groups.append((trunk,count))
        trunk=word(start)
    assert len(used)==word(36)
    return groups

def compare(folder,name,steps,reference,subject):
    a=folder/(name+".ref")
    b=folder/(name+".db")
    reopen="PRAGMA page_count; PRAGMA freelist_count; SELECT name,rootpage FROM sqlite_schema ORDER BY rowid;"
    for index,sql in enumerate(steps):
        l,r=command(reference,a,sql),command(subject,b,sql)
        if l!=r or l[0]!=0:
            return dict(name=name,step=index,reason="cli",expected=repr(l),actual=repr(r))
        x,y=a.read_bytes(),b.read_bytes()
        z=command(reference,b,"PRAGMA integrity_check;")
        if z!=(0,b"ok\n",b""):
            return dict(name=name,step=index,reason="integrity",actual=repr(z))
        inspect(y)
        l,r=command(reference,a,reopen),command(subject,b,reopen)
        if l!=r or l[0]!=0:
            return dict(name=name,step=index,reason="reopen",expected=repr(l),actual=repr(r))
        if x!=y:
            at=next((i for i,(l,r) in enumerate(zip(x,y)) if l!=r),min(len(x),len(y)))
            return dict(name=name,step=index,reason="byte",offset=at,length=[len(x),len(y)],expected=x[at:at+16].hex(),actual=y[at:at+16].hex())
    return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("reference",type=Path)
    parser.add_argument("subject",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--case",default="")
    args=parser.parse_args()
    traces=[(name,steps) for name,steps in cases() if args.case in name]
    exact=0
    failed=[]
    with tempfile.TemporaryDirectory() as work:
        for name,steps in traces:
            with tempfile.TemporaryDirectory(dir=work) as folder:
                result=compare(Path(folder),name,steps,args.reference.resolve(),args.subject.resolve())
            if result:
                failed.append(result)
                if len(failed)<=12:print(result,flush=True)
                exact+=result["step"]
            else:exact+=len(steps)
    total=sum(len(steps) for _,steps in traces)
    print(f"{len(traces)-len(failed)}/{len(traces)} traces and {exact}/{total} steps exact")
    if args.report:
        args.report.write_text(json.dumps(dict(traces=len(traces),steps=total,passed=exact,failures=failed),indent=2))
    raise SystemExit(int(bool(failed)))
if __name__=="__main__":main()
