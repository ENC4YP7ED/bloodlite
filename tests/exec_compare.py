#!/usr/bin/env python3
"""Exercise callback-free sqlite3_exec and retained native statements.
Compare all serialized images, status, stdout and stderr byte for byte.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def histories():
    insert = lambda n: f"xINSERT INTO t VALUES({n},'r{n}',{n})"
    check = ["pSELECT k,s,n FROM t ORDER BY k", "s", "f", "@"]
    init = ["xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT NOT NULL,n INT)"]
    def case(name, steps):
        return name, init + steps + check
    yield case("bare", ["xBEGIN",insert(1),"xCOMMIT","@", "xBEGIN;",insert(2),"xEND;", "@",
                         "xBEGIN",insert(3),"xROLLBACK",insert(4)])
    yield case("case-space", ["x \tbEgIn \r\n;", "x \tiNsErT InTo t VALUES(1,'hello',+2);\r\n",
                              "xE\nND", "x EnD\t;  ", "xBEGIN; \n", insert(2), "x ROLLBACK \t ;"])
    yield case("empty", ["x","x;","x  \r\n\t", "x;;;", "xBEGIN;;","xCOMMIT;;"])
    yield case("comments", ["x/*pre*/ BEGIN -- tail", "xINSERT /*x*/ INTO t VALUES(1,'he;llo',-2);",
                            "xCOMMIT /*yes*/; ", "xBEGIN;-- test\n", "xROLLBACK; /*end*/"])
    yield case("no-tx", ["xCOMMIT","xEND","xROLLBACK","zBEGIN","zBEGIN","xROLLBACK","zEND"])
    yield case("nested", ["xBEGIN",insert(1),"xBEGIN","xEND","xBEGIN TRANSACTION",insert(2),"xROLLBACK TRANSACTION"])
    yield case("savepoints", ["xBEGIN IMMEDIATE",insert(1),"xSAVEPOINT s",insert(2),
                              "xROLLBACK TO s","xRELEASE s","xCOMMIT"])
    yield case("multistatement", ["xBEGIN;INSERT INTO t VALUES(1,'a',1);END;",
                                  "xBEGIN;INSERT INTO t VALUES(2,'b',2);ROLLBACK;",
                                  "xBEGIN;INSERT INTO t VALUES(3,'c',3);INSERT INTO t VALUES(1,'d',4);COMMIT;",
                                  "xROLLBACK", "xINSERT INTO t VALUES(4,'a',4);SELECT * FROM t;"])
    yield case("utf8", ["xCREATE TABLE 流れ(値 TEXT)", "xBEGIN", "xINSERT INTO 流れ VALUES('Δ''🍎');",
                         "xINSERT INTO t VALUES(1,'ö;\n雪',-3);", "xINSERT INTO t VALUES(NULL,'α',TRUE),(NULL,'β',FALSE);","xEND"])
    yield case("returning-commit", ["xBEGIN","pINSERT INTO t VALUES(10,'abc',123) RETURNING k,s",
                                   "s","xCOMMIT","xEND","s","f","xCOMMIT"])
    yield case("returning-rollback", ["xBEGIN","pINSERT INTO t VALUES(1,'abc',1),(2,'def',2) RETURNING k",
                                     "s","xROLLBACK","s","s","f",insert(9)])
    yield case("returning-exec", ["xBEGIN","xINSERT INTO t VALUES(NULL,'one',1),(NULL,'two',2) RETURNING k;",
                                 "xEND","xSELECT * FROM t"])
    yield case("retained-read", [insert(1),insert(2),"xBEGIN","pSELECT k,s FROM t ORDER BY k","s",
                                "xROLLBACK","s","s","r","s","f"])
    yield case("retained-write", ["pINSERT INTO t VALUES(?1,'bound',-2)", "b11","xBEGIN","s","r",
                                  "xROLLBACK","@","xBEGIN","s","r","b12","s","f","xCOMMIT"])
    yield case("retained-literals", ["pINSERT INTO t VALUES(NULL,'a',1),(NULL,'b',2)","xBEGIN","s",
                                     "r","xROLLBACK","s","r","xBEGIN","s","xEND","f"])
    for ext in (0,1):
        yield case("errors-"+str(ext), ["e"+str(ext),insert(1),insert(1),"xINSERT INTO t VALUES(2,NULL,3)",
                   "xINSERT INTO t VALUES('not-an-id','bad',0)", "xINSERT INTO t VALUES(2,'ok',2),(1,'dup',3)",
                   "zINSERT INTO t VALUES(1,'bad',4)","xBEGIN",insert(2), "xROLLBACK",insert(3)])
    for i, bad in enumerate(("BEGINX","BEGIN now","COMMIT INVALID","END x","ROLLBACK xyz", "BEGIN + 1",
                              "BEGIN;SELECT ^;","COMMIT;SELECT ^;","INSERT INTO t VALUES(2,'x',9) junk",
                              "INSERT INTO t VALUES(2,'x',9),", "INSERT INTO t VALUES(2,'x',9); SELECT ^;",
                              "INSERT INTO t VALUES(2,'a',3),(3,'b',);", "INSERT INTO t VALUES(2,'oops,3);")):
        yield case("trailing-"+str(i),["xBEGIN",insert(1),"x"+bad,"xROLLBACK"])
    yield case("busy-read-commit", [insert(1),insert(2),"xBEGIN","pSELECT k FROM t ORDER BY k","s",
                                  "xCOMMIT","s","s","f"])
    yield case("busy-write-rollback", ["pINSERT INTO t VALUES(6,'keep',1) RETURNING k","s",
                                      "xBEGIN","xROLLBACK","f"])
    yield case("failing-prefix", ["xBEGIN","xINSERT INTO t VALUES(1,'x',9); INVALID","xROLLBACK"])
    yield case("retried-write", ["pINSERT INTO t VALUES(NULL,'text',1)",
                                 "xBEGIN","s","r","xROLLBACK","xBEGIN","s","r","s","r","xEND","f"])
    yield case("same-script", ["xBEGIN; INSERT INTO t VALUES(1,'x',1);END; BEGIN;ROLLBACK;"])
    yield case("integer-types", ["xBEGIN","xINSERT INTO t VALUES(-128,'a',+127)",
                                 "xINSERT INTO t VALUES(-1,'b',-32768)", "xINSERT INTO t VALUES(0,'c',128)",
                                 "xINSERT INTO t VALUES(NULL,'d',2147483648)","xCOMMIT"])
    yield case("default-tx", ["xBEGIN DEFERRED TRANSACTION","xSAVEPOINT s","xRELEASE s",
                              "xEND TRANSACTION", "xBEGIN EXCLUSIVE",insert(1),"xROLLBACK TRANSACTION"])
    yield case("literal-errors", ["xINSERT INTO t VALUES(1,'f',9);",
                                 "xINSERT INTO t VALUES(1,'duplicate',1)","xBEGIN",insert(2),"xCOMMIT"])
    yield case("tabs-newline", ["xBEGIN\n;", "xINSERT\tINTO\nt\nVALUES(1,'v',+ 1)\r;", "xEND \r\n;"])
    yield case("pending-rows",["xBEGIN","pINSERT INTO t VALUES(1,'one',1),(2,'two',2),(3,'three',3) RETURNING k,s",
                               "s","xSELECT * FROM t","s","xROLLBACK","s","s","f"])
    yield case("leading-whitespace", ["x  BEGIN", "x\t INSERT INTO t VALUES(1,'q',123)", "x\r\nEND ",
                                     "x BEGIN","x   INSERT INTO t VALUES(2,'z',1)", "x ROLLBACK"])
    yield case("boundary",["xBEGIN"]+[insert(n) for n in range(1,270)]+["xEND","@","xBEGIN"]+
               [insert(n) for n in range(270,310)]+["xROLLBACK"])
    yield case("readonly",["xPRAGMA query_only=ON","xBEGIN",insert(1),"xEND","xPRAGMA query_only=OFF",insert(1)])


def build(src,inc,lib,dest):
    subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-I"+str(inc.resolve()),str(src),
                    str(lib.resolve()),"-lpthread","-ldl","-lm","-o",str(dest)],check=True)


def trace(exe,commands):
    with tempfile.TemporaryDirectory() as tmp:
        cwd=Path(tmp)
        p=subprocess.run([exe],cwd=cwd,input=b"".join(x.encode()+b"\0" for x in commands),
                         capture_output=True,timeout=20)
        files={f.name:f.read_bytes() for f in cwd.iterdir() if f.is_file()}
        return dict(stdout=p.stdout,stderr=p.stderr,status=p.returncode,files=files)


def main():
    parser=argparse.ArgumentParser()
    for arg in ("sqlite3","oracle_header_dir","oracle_library","compat_dir"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--report",type=Path)
    a=parser.parse_args()
    src=Path(__file__).with_name("exec_probe.c").resolve()
    library=a.compat_dir/"libbloodlite_compat.a"
    sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    ref=subprocess.check_output([a.sqlite3.resolve(),":memory:","SELECT sqlite_version(),sqlite_source_id()"]).strip()
    if not ref.startswith(b"3.55.0|"):raise ValueError("Expected SQLite 3.55.0")
    failures=[]
    exact=steps=images=cases=0
    with tempfile.TemporaryDirectory() as temp:
        tmp=Path(temp)
        version=tmp/"version.c"
        version.write_text('#include "sqlite3.h"\n#include <stdio.h>\nint main(void){printf("%s|%s",sqlite3_libversion(),sqlite3_sourceid());}\n')
        build(version,a.oracle_header_dir,a.oracle_library,tmp/"version")
        if subprocess.check_output([tmp/"version"])!=ref:raise ValueError("Wrong SQLite test library")
        build(src,a.oracle_header_dir,a.oracle_library,tmp/"ref")
        build(src,a.compat_dir,library,tmp/"bl")
        for label,commands in histories():
            x,y=[trace(tmp/k,commands) for k in ("ref","bl")]
            if x["status"] or x["stderr"] or not x["files"]:raise RuntimeError((label,x["status"],x["stderr"]))
            cases+=1
            steps+=len(commands)
            images+=len(x["files"])
            if x==y:
                exact+=1
                continue
            issue=dict(case=label,fields=[k for k in x if x[k]!=y[k]])
            if "stdout" in issue["fields"]:
                rows=[i["stdout"].splitlines() for i in (x,y)]
                first=next((i for i,(l,r) in enumerate(zip(*rows)) if l!=r),min(map(len,rows)))
                issue.update(step=first+1,command=commands[first] if first<len(commands) else None,
                             lines=[r[first].decode(errors="replace") if first<len(r) else "" for r in rows])
            if "files" in issue["fields"]:
                issue["images"]=[k for k in sorted(x["files"].keys()|y["files"].keys()) if x["files"].get(k)!=y["files"].get(k)]
                issue["detail"]={}
                for k in issue["images"]:
                    a0,b0=x["files"].get(k),y["files"].get(k)
                    def summary(data):
                        return None if data is None else dict(size=len(data),sha256=hashlib.sha256(data).hexdigest())
                    at=next((i for i,(l,r) in enumerate(zip(a0 or b"",b0 or b"")) if l!=r),min(len(a0 or b""),len(b0 or b"")))
                    issue["detail"][k]=dict(first_byte=at,expected=summary(a0),actual=summary(b0))
            print(issue)
            failures.append(issue)
    result=dict(reference=ref.decode(),client=sha(src),oracle=sha(a.oracle_library),candidate=sha(library),
                cases=cases,exact=exact,steps=steps,images=images,failures=failures)
    if a.report:a.report.write_text(json.dumps(result,indent=2)+"\n")
    print(f"{exact}/{cases} exact native histories across {steps} records, {images} serialized images")
    return int(bool(failures))


if __name__=="__main__":
    raise SystemExit(main())
