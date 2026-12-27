"""Reopen a large file with explicit row terminators and fallback queries.

Run with oracle candidate [report.json] [optional-protocol-probe].
The helper is optional so the same CLI tests run directly on Windows.
"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile


def execute(exe, wd, sql, flags=(), stdin=False):
    args=[exe,*flags,"case.db"]
    if not stdin:
        args.append(sql)
    p=subprocess.run(args,cwd=wd,input=(sql+"\n").encode() if stdin else b"",
                     capture_output=True,timeout=25)
    return dict(code=p.returncode,out=p.stdout,err=p.stderr,
                files={x.name:x.read_bytes() for x in wd.iterdir() if x.is_file()})


def cases():
    hit="SELECT label,points FROM t WHERE k=17001;"
    miss="SELECT label FROM t WHERE k=99999;"
    for ending in ("\n","\r\n","|END|",r"\r\n","", "💉","a\nb","'quoted'"):
        for sql in (hit,miss,"SELECT label FROM t WHERE k=2;","SELECT label,points FROM t WHERE k=3;"):
            yield sql,["-newline",ending],True
        for sql in ("SELECT label FROM t WHERE k=17001 LIMIT 1;",hit+miss+hit,
                    "SELECT unknown FROM t WHERE k=1;"):
            yield sql,["-newline",ending],False
    yield hit,["-newline","A","-newline","B"],True
    yield hit,["-readonly","-newline","END"],True
    yield hit,["-header","-newline","END"],None
    yield hit,["-cmd","SELECT 20;","-newline","END"],None
    yield hit,["-newline","END","-separator","<>"],None
    yield hit,["-newline","","-header"],None
    yield hit,["-newline","END","-nullvalue","n/a"],None
    yield hit,["-cmd",".mode csv","-newline","END"],None
    yield "BEGIN; INSERT INTO t VALUES(40000,'other',5); COMMIT;"+hit,["-newline","END"],False
    yield hit+"BEGIN; DELETE FROM t WHERE k=2; ROLLBACK;",["-newline","END"],False
    yield "SELECT * FROM t WHERE k=1;",[],False
    yield "SELECT count(*) FROM t;",[],False


def main():
    oracle,candidate=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    probe=str(Path(sys.argv[4]).resolve()) if len(sys.argv)>4 else None
    with tempfile.TemporaryDirectory() as td:
        setup="""PRAGMA page_size=4096; CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT, points INTEGER);
          WITH RECURSIVE seq(v) AS (VALUES(1) UNION ALL SELECT v+1 FROM seq WHERE v<30000)
          INSERT INTO t SELECT v,CASE v WHEN 2 THEN 'a'||char(10)||'b'||char(10)
             WHEN 3 THEN NULL ELSE printf('stable-%06d-Å',v) END,v%997 FROM seq;"""
        seed=execute(oracle,Path(td),setup)
        assert not seed["code"] and not seed["err"],seed["err"]
        data=seed["files"]["case.db"]
        assert len(data)>=524288
    rows=[]
    for i,(query,flags,expected) in enumerate(cases()):
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            left,right=Path(l),Path(r)
            for path in (left,right):
                (path/"case.db").write_bytes(data)
            a=execute(oracle,left,query,flags,bool(i%2))
            if expected is not None and probe:
                cmd=[probe,"case.db",query]
                if "-newline" in flags:
                    cmd.append(flags[-1])
                p=subprocess.run(cmd,cwd=right,capture_output=True,timeout=15,check=True)
                header,_,raw=p.stdout.partition(b"\n")
                assert header.startswith(b"ok ")==expected,(query,flags,header)
                if expected:
                    assert raw==a["out"],(query,flags,raw[:100],a["out"][:100])
            b=execute(candidate,right,query,flags,bool(i%2))
            for stage in range(2):
                if stage:
                    stmt="SELECT count(*),sum(points) FROM t;"
                    a,b=[execute(exe,path,stmt) for exe,path in ((oracle,left),(candidate,right))]
                for key in a:
                    if a[key]!=b[key]:
                        raise AssertionError((query,flags,stage,key,repr(a[key])[:120],repr(b[key])[:120]))
            rows.append(dict(query=query,flags=flags,stdin=bool(i%2),
                             probe=expected if probe else None))
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(rows,indent=2)+"\n")
    print(len(rows),"exact CLI sessions including restarts")


if __name__=="__main__":
    main()
