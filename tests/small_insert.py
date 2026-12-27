#!/usr/bin/env python3
"""Compare CLI and embedded small batches without normalizing any output."""
import argparse, json, os, subprocess, tempfile
from pathlib import Path


def cases():
    status = "SELECT changes(),total_changes(),last_insert_rowid(); SELECT rowid,* FROM t ORDER BY rowid;"
    for count in (1, 2, 3, 8, 16, 32):
        def batch(start):
            return "InSeRt\tINTO T VaLuEs " + ",".join(
                f"({k}, 'λ;{k}''s', - {k})" for k in range(start, start+count)) + ";"
        yield f"end-{count}", batch(1).rstrip(";")
        yield f"tail-{count}", batch(1)+batch(count+1)+status
        yield f"duplicate-{count}", batch(1)+"\n"+batch(1)
        yield f"late-{count}", batch(1)[:-1]+",(1,'conflict',0);"
        yield f"savepoint-{count}", "BEGIN;"+batch(1)+"SAVEPOINT x;"+batch(count+1)+"ROLLBACK TO x;RELEASE x;COMMIT;"
    for label,sql in [
        ("extra","INSERT INTO t VALUES (1,'a',1),(2,'b',2) RETURNING k,s;"),
        ("null","INSERT INTO t VALUES (NULL,'a',1),(NULL,'b',2);"),
        ("coerce","INSERT INTO t VALUES ('3','t',TRUE),(5,4,'5');"),
        ("comment","INSERT INTO t VALUES (1,'a',1),/*x*/(2,'b',2);"),
        ("space","  INSERT   INTO t VALUES (1,'a',1),(2,'b',2);"),
        ("too-few","INSERT INTO t VALUES (1,2);"),
        ("bad-count","INSERT INTO t VALUES (1,'x',2),(2,'a');"),
        ("expression","INSERT INTO t VALUES (1,upper('s'),3),(2, 'foo',-1);"),
        ("syntax","INSERT INTO t VALUES (1,'a',1),(2,'b',);"),
        ("missing","INSERT INTO missing VALUES (1,'ok',2);"),
        ("unicode","CREATE TABLE 金(v);INSERT INTO 金 VALUES('foo'),('bar');SELECT * FROM 金;"),
        ("spill","INSERT INTO t VALUES (1,'x',2),(2,'"+"λ"*2600+"',4);"),
        ("wide","INSERT INTO t VALUES(9223372036854775806,'a',1),(9223372036854775807,'b',2);"),
        ("reserved",'CREATE TABLE "select"(x);\nINSERT INTO select VALUES(1),(2);'),
        ("after","INSERT INTO t VALUES (1,'a',1),(2,NULL,3);"),
    ]:
        yield label,sql


def compile_client(include, lib, exe):
    client=Path(__file__).with_name("small_insert_probe.c").resolve()
    subprocess.run([os.environ.get("CC","cc"), "-std=c11","-O2","-I"+str(include.resolve()),
                    str(client),str(lib.resolve()),"-lpthread","-ldl","-lm","-o",str(exe)],check=True)


def trace(exe, script, api):
    with tempfile.TemporaryDirectory() as tmp:
        cwd=Path(tmp)
        cmd=[exe] if api else [exe,"out.db"]
        p=subprocess.run(cmd,cwd=cwd,input=script.encode(),capture_output=True,timeout=10)
        return p.returncode,p.stdout,p.stderr,{f.name:f.read_bytes() for f in cwd.iterdir() if f.is_file()}


def main():
    parser=argparse.ArgumentParser()
    for arg in ("sqlite","blood","header","library","compat"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--report",type=Path)
    a=parser.parse_args()
    fails=[]
    n=0
    with tempfile.TemporaryDirectory() as tmp:
        sql=Path(tmp)/"sql"
        bl=Path(tmp)/"bl"
        compile_client(a.header,a.library,sql)
        compile_client(a.compat,a.compat/"libbloodlite_compat.a",bl)
        for label,body in cases():
            script=("PRAGMA page_size=512; CREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT NOT NULL,n INT);\n"
                    +body+"\nSELECT changes(),total_changes(),last_insert_rowid();SELECT * FROM t ORDER BY k;\n")
            for mode,x,y in (("native",sql,bl),("cli",a.sqlite.resolve(),a.blood.resolve())):
                n+=1
                left,right=[trace(exe,script,mode=="native") for exe in (x,y)]
                if left!=right:
                    for key,r,s in zip(("exit","stdout","stderr","files"),left,right):
                        if r==s:continue
                        if key in ("stdout","stderr"):
                            at=next((i for i,(l,h) in enumerate(zip(r,s)) if l!=h),min(len(r),len(s)))
                            print(label,mode,key,at,r[at:at+80],s[at:at+80])
                        fails.append((label,mode,key))
    print(n,"cases",len(fails),"discrepancies",fails)
    if a.report:a.report.write_text(json.dumps(dict(cases=n,failures=fails),indent=2)+"\n")
    return int(bool(fails))


if __name__=="__main__":
    raise SystemExit(main())
