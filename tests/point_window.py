"""Reopen large files through a bounded point lookup or full-engine fallback.

Compile tests/window_probe.c against the same Blood library as the candidate.
Run with: oracle previous candidate probe [report.json]
"""
from pathlib import Path
import fcntl
import json
import subprocess
import sys
import tempfile

oracle, old, candidate, probe = [str(Path(p).resolve()) for p in sys.argv[1:5]]
report=[]
query="SELECT label,points FROM t WHERE k=17001;"


def execute(exe, wd, sql, flags=(), stdin=False):
    args=[exe,*flags,"case.db"]
    if not stdin:
        args.append(sql)
    p=subprocess.run(args,cwd=wd,input=(sql+"\n").encode() if stdin else b"",
                     capture_output=True,timeout=20)
    return dict(code=p.returncode,out=p.stdout,err=p.stderr,
                files={x.name:x.read_bytes() for x in wd.iterdir() if x.is_file()})


def seed(width=4096, extra="", encoding="UTF-8", count=30000):
    with tempfile.TemporaryDirectory() as name:
        sql=(f"PRAGMA page_size={width}; PRAGMA encoding='{encoding}';"
             "CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT, points INTEGER);"
             "WITH RECURSIVE seq(v) AS (VALUES(1) UNION ALL SELECT v+1 FROM seq WHERE v<"
             f"{count}) INSERT INTO t SELECT v,printf('stable-%06d-Å',v),v%997 FROM seq;"+extra)
        result=execute(oracle,Path(name),sql)
        assert not result["code"] and not result["err"], str(result["err"])[:160]
        data=result["files"]["case.db"]
        assert len(data)>=524288
        return data


def inspect(wd,sql):
    p=subprocess.run([probe,"case.db",sql],cwd=wd,capture_output=True,timeout=10)
    assert p.returncode==0,(sql,p.returncode,p.stderr[:80])
    header,_,out=p.stdout.partition(b"\n")
    if header==b"fallback":
        return False,b"",0
    status,levels,size=header.split()
    assert status==b"ok" and 1<=int(levels)<=4 and 8192<int(size)<=24576
    return True,out,int(size)


def check(name,data,sql,flags=(),expect=None):
    with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
        left,right=Path(l),Path(r)
        for wd in (left,right):
            (wd/"case.db").write_bytes(data)
        hit,raw,amount=inspect(right,sql)
        if expect is not None:
            assert hit==expect,(name,sql,hit,expect)
        for j,(stmt,mode) in enumerate([(sql,flags),("SELECT count(*) FROM t;",[])]):
            stdin=bool((len(report)+j)%2)
            x=execute(oracle,left,stmt,mode,stdin)
            y=execute(candidate,right,stmt,mode,stdin)
            for key in x:
                assert x[key]==y[key],(name,stmt,mode,key,repr(x[key])[:100],repr(y[key])[:100])
            if not j and not mode and hit:
                assert x["code"]==0 and x["err"]==b"" and x["out"]==raw
        report.append(dict(name=name,sql=sql,flags=flags,probe=hit,bytes=amount))


def blocked_or_corrupt(data):
    with tempfile.TemporaryDirectory() as name:
        wd=Path(name)
        path=wd/"case.db"
        path.write_bytes(data)
        for suffix in ("-wal","-shm","-journal"):
            side=wd/("case.db"+suffix)
            side.write_bytes(b"busy")
            x=execute(old,wd,query)
            assert x==execute(candidate,wd,query) and x["code"]==2
            side.unlink()
        with path.open("r+b") as f:
            fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            # Reading the image through another descriptor would drop
            # this process's POSIX lock when that descriptor closed.
            rows=[]
            for exe in (old,candidate):
                p=subprocess.run([exe,"case.db",query],cwd=wd,capture_output=True,timeout=10)
                rows.append((p.returncode,p.stdout,p.stderr))
            assert rows[0]==rows[1] and rows[0][0]==2
            assert f.read()==data
        # The probe itself must decline malformed paths. The original CLI
        # remains the reference for application-specific diagnostics.
        for off,value in [(0,0),(31,0),(35,1),(39,1),(4096,0),(4104,255),(4108,255)]:
            bad=bytearray(data)
            bad[off]=value
            assert bad!=data
            path.write_bytes(bad)
            assert not inspect(wd,query)[0],off
            assert execute(old,wd,query)==execute(candidate,wd,query),off


def main():
    data=seed(count=100000)
    for n in ("1","0007","113","17001","50000","99999","100000","100001","9223372036854775807"):
        for cols in ("k","label,points","rowid,oid,_rowid_"):
            check("multi-level",data,f"SELECT {cols} FROM t WHERE k={n};",expect=True)
    for width in (512,1024,2048,4096,8192):
        image=seed(width)
        for key in (5,17001,30001):
            check(f"width-{width}",image,f"SELECT label FROM t WHERE k={key};",expect=None if width<4096 else width==4096)
    for enc in ("UTF-16be","UTF-16le"):
        check(enc,seed(encoding=enc),query)
    for flags in (["-readonly"],["-header","-csv"],["-json"],["-separator","<>"],
                  ["-quote"],["-cmd","SELECT 10;","-header"],["-cmd",".mode json"]):
        check("flags",data,query,flags)
    for sql in ("SELECT missing FROM t WHERE k=2;","SELECT * FROM t WHERE k=17001;",
                "SELECT k FROM t WHERE k=-1;","SELECT k FROM t WHERE k=17 LIMIT 0;",
                "SELECT label FROM t WHERE points=1;","SELECT k+1 FROM t WHERE k=50;",
                "SELECT k FROM t WHERE k=3 OR k=4;",query+query,
                query+"BEGIN; DELETE FROM t WHERE k=1; ROLLBACK;",
                query+"BEGIN; INSERT INTO t VALUES(100001,'a',5); COMMIT;"):
        check("fallback",data,sql,expect=False)
    for name,suffix in (("overflow","UPDATE t SET label=hex(zeroblob(9000)) WHERE k=17001;"),
                        ("index","CREATE INDEX ix ON t(points);"),
                        ("extra","CREATE TABLE u(x);"),
                        ("view","CREATE VIEW v AS SELECT * FROM t;"),
                        ("virtual","ALTER TABLE t ADD COLUMN a AS (k+2);")):
        check(name,seed(extra=suffix),query,expect=False)
    blocked_or_corrupt(data)
    if len(sys.argv)>5:
        Path(sys.argv[5]).write_text(json.dumps(report,indent=2)+"\n")
    print(len(report),"exact sessions including restart,",sum(r["probe"] for r in report),
          "direct probe successes, 4 blocked opens and 7 damaged-image fallbacks")


if __name__=="__main__":
    main()
