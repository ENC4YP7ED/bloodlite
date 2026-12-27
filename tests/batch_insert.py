#!/usr/bin/env python3
"""Compare unsanitized output, errors, changes, file bytes, and reopen results."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import subprocess


def cases():
    schema = 'CREATE TABLE t(k INTEGER PRIMARY KEY, s TEXT NOT NULL, v INT);'
    read = 'SELECT changes(),total_changes(),last_insert_rowid(); SELECT rowid,* FROM t ORDER BY rowid;'
    def values(start, count):
        return "INSERT INTO t VALUES "+",".join(f"({k},'row-{k}''s;λ',-{k})" for k in range(start,start+count))+";"
    for mode in ("OFF","FAST","ON"):
        for n in (1,2,3,16,24,31,128,182,500):
            yield f"split-{mode}-{n}", [
                f"PRAGMA page_size=512;PRAGMA secure_delete={mode};BEGIN;"+schema+values(1,n)+"COMMIT;"+read,
                f"PRAGMA secure_delete={mode};BEGIN;"+values(n+1,19)+"COMMIT;"+read]
    for name, stmt in (
        ("rowid", "INSERT INTO t VALUES(-5,'a',1),(NULL,'b',2),(0,'c',3),(NULL,'d',4);"),
        ("not-null", "INSERT INTO t VALUES(1,'ok',1),(2,NULL,2);"),
        ("duplicate", "INSERT INTO t VALUES(1,'ok',1),(2,'ok',2),(1,'duplicate',3);"),
        ("arity", "INSERT INTO t VALUES(1,'ok',1),(2,'short');"),
        ("parse", "INSERT INTO t VALUES(1,'x',22),(2,'incomplete',);"),
        ("syntax", "INSERT INTO t VALUES(1,'x',22),(2,'bad',3) blah;"),
        ("filter", "INSERT INTO t VALUES(1,'a',1),(1,'b',2) ON CONFLICT(k) DO UPDATE SET s=excluded.s;"),
        ("readonly", "PRAGMA query_only=ON; INSERT INTO t VALUES(1,'one',1),(2,'two',2);"),
        ("coerce", "INSERT INTO t VALUES(1,111,'444'),(2,'two',NULL);"),
        ("named", "INSERT INTO t(s,k,v) VALUES('one',2,1),('two',1,2);"),
        ("id-quoted", "INSERT INTO \"t\" VALUES (1,'one',1),(2,'t',4);"),
        ("comments", "INSERT /*a*/ INTO t VALUES(1,'雪',-1),/*b*/(2,'abc',3);"),
        ("rollback", "BEGIN;"+values(5,25)+"SAVEPOINT s;"+values(30,26)+"ROLLBACK TO s; RELEASE s;COMMIT;"),
        ("rollback-all", "BEGIN;"+values(1,61)+"ROLLBACK;"),
        ("duplicate-after-split", "BEGIN;"+values(1,260)[:-1]+",(259,'last',1);\nROLLBACK;"),
        ("large-text", "INSERT INTO t VALUES(1,'abc',2),(2,'"+("🤍"*2000)+"',1);"),
        ("empty-and-long", "INSERT INTO t VALUES(NULL,'',2),(NULL,'a\nb',NULL),(NULL,'"+"x"*58+"',10);"),
        ("trigger", "CREATE TRIGGER up AFTER INSERT ON t BEGIN UPDATE t SET v=42 WHERE k=NEW.k;END;"+values(1,8)),
        ("index", "CREATE INDEX j ON t(v);"+values(1,12)),
        ("count", "PRAGMA count_changes=ON;"+values(1,9)),
        ("returning", values(1,9)[:-1]+" RETURNING k,s;"),
    ):
        yield name, [schema, stmt+"\n"+read]


def run(exe, directory, text):
    p = subprocess.run([exe, "out.db"], cwd=directory, input=(text+"\n").encode(),
                       capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr,{f.name:f.read_bytes() for f in directory.iterdir() if f.is_file()}


def native(args, root):
    client=Path(__file__).with_name("batch_insert_probe.c").resolve()
    outputs=[]
    for name,header,lib in (("oracle",args.header,args.library),("candidate",args.compat,args.compat/"libbloodlite_compat.a")):
        path=root/name
        path.mkdir()
        exe=root/(name+"-probe")
        subprocess.run([os.environ.get("CC","cc"),"-std=c11","-O2","-I"+str(header.resolve()),str(client),
                        str(lib.resolve()),"-lpthread","-ldl","-lm","-o",str(exe)],check=True)
        p=subprocess.run([exe],cwd=path,capture_output=True,timeout=20)
        image=(path/"out.db").read_bytes()
        verify=subprocess.run([args.sqlite.resolve(),"-readonly",path/"out.db","PRAGMA integrity_check;"],capture_output=True,timeout=20)
        assert p.returncode==0 and (verify.returncode,verify.stdout,verify.stderr)==(0,b"ok\n",b"")
        outputs.append((p.returncode,p.stdout,p.stderr,image))
    assert outputs[0]==outputs[1], "reusable statement probe differed"
    print(f"Native output matched {len(outputs[0][1])} stdout bytes, {len(outputs[0][3])} image bytes")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("sqlite",type=Path)
    parser.add_argument("blood",type=Path)
    parser.add_argument("--header",type=Path)
    parser.add_argument("--library",type=Path)
    parser.add_argument("--compat",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    failures=[]
    count=0
    for name,steps in cases():
        with tempfile.TemporaryDirectory() as tmp:
            left,right=Path(tmp)/"a",Path(tmp)/"b"
            left.mkdir()
            right.mkdir()
            for step,text in enumerate(steps+["PRAGMA integrity_check;\n.dump"]):
                count+=1
                a,b=run(args.sqlite.resolve(),left,text),run(args.blood.resolve(),right,text)
                if a!=b:
                    fields=[k for k,x,y in zip(("exit","stdout","stderr","files"),a,b) if x!=y]
                    failures.append((name,step,fields))
    print(count-len(failures),"/",count,"exact steps",failures)
    if args.report:
        args.report.write_text(json.dumps(dict(steps=count,failures=failures),indent=2)+"\n")
    if args.compat:
        assert args.header and args.library, "supply --header and --library for native checks"
        with tempfile.TemporaryDirectory() as tmp:
            native(args,Path(tmp))
    return int(bool(failures))


if __name__=="__main__":
    raise SystemExit(main())
