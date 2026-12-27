#!/usr/bin/env python3
"""Check command-line option order, literal option payloads and shared state."""
import json, subprocess, sys, tempfile
from pathlib import Path


def cases():
    before="SELECT 2 AS x,'a b' AS tag,NULL AS missing;"
    after="SELECT 3 AS x,'c,d' AS tag,NULL AS missing;"
    options=[["-"+m] for m in ["list","csv","json","quote","tabs","column","box",
        "markdown","table","line","html","ascii","header","noheader"]]
    options.extend([["-header","-quote"],["--header","--csv"],["-separator","<>"],
        ["-nullvalue","n/a"],["-newline","END"],["-separator",""],["-newline",""],
        ["-separator",r"\t"],["-separator","📦"],["-nullvalue","O'Brien"],
        ["-separator",";\n.print this-is-data\n"],["-nullvalue","-cmd"]])
    for opts in options:
        yield [*opts,"-cmd",before,":memory:",after]
        yield ["-cmd",before,*opts,":memory:",after]
        yield ["-cmd",before,*opts,"-cmd",after,"-list",":memory:",before]
    yield ["-cmd","SELECT 2,'a';","-header","-quote",":memory:","SELECT 3,'b';"]
    yield ["-header","-quote","-cmd","SELECT 2,'a';",":memory:","SELECT 3,'b';"]
    yield ["-cmd",".mode csv","-list",":memory:",after]
    yield ["-cmd",".headers off","-column",":memory:",after]
    yield ["-cmd",".mode json","-quote","-header",":memory:",after]
    yield ["-cmd",".separator @","-csv",":memory:",after]
    yield ["-header","-cmd",before,"-noheader","-cmd",after,"-header",":memory:",before]
    yield ["-cmd",before,"-csv","-cmd",after,"-separator","!!",":memory:",before]
    yield ["-cmd",before,"-header","-cmd","SELECT * FROM bad","-quote",":memory:",after]
    yield ["-cmd","SELECT * FROM bad","-bail",":memory:",after]
    yield ["-cmd","CREATE TABLE t(x)","-readonly",":memory:",after]
    yield ["--cmd",before,"-csv",":memory:"]
    yield ["-cmd","BEGIN; CREATE TABLE t(x); INSERT INTO t VALUES(41);","-header",
           "-cmd","SELECT * FROM t;","-csv","-cmd","INSERT INTO t VALUES(42); COMMIT;",
           "case.db","SELECT * FROM t;"]

    modes=["-list","-csv","-json","-quote","-tabs","-column","-box",
           "-markdown","-table","-line","-html","-ascii"]
    for first in modes:
        for second in modes:
            yield [first,"-cmd",before,second,":memory:",after]
            yield ["-cmd",".mode "+first[1:],"-cmd",before,second,":memory:"]
        yield ["-header","-cmd",before,first,"-cmd",after,"-noheader",":memory:"]
        yield ["-cmd",".separator @ EOL","-cmd",before,first,":memory:",after]
        yield ["-cmd",".nullvalue missing","-cmd",before,first,":memory:",after]
        yield ["-cmd",".headers off","-cmd",before,first,":memory:",after]
    for option in (["-separator","<>"],["-newline","END"],["-nullvalue","n/a"]):
        yield [*option,"-cmd",before,"-csv",":memory:",after]
        yield ["-cmd",before,"-csv",*option,":memory:",after]
        yield ["-cmd",before,*option,"-csv",":memory:",after]
        yield ["-cmd",before,*option,"-cmd",after,*option,":memory:"]
    for error in ["SELECT * FROM absent;","SELECT 5+;","SELECT 1 FROM no_table;",
                  ".mode bogus",".headers",".separator",".nullvalue",
                  ".headers on extra",".bad",".NotHere word",".no-such-command"]:
        yield ["-cmd",error,"-csv",":memory:",after]
        yield ["-cmd",before,"-header","-cmd",error,"-quote",":memory:"]
        yield ["-cmd",before,"-cmd",error,"-bail","-csv",":memory:",after]
        yield ["-cmd",before,"-csv",":memory:",error]
    yield ["-cmd","SELECT 1;","-cmd",".quit","-header",":memory:",after]
    yield ["-cmd","BEGIN;","-header","-cmd","CREATE TEMP TABLE tmp(x);",
           "-cmd","INSERT INTO tmp VALUES (1),(2);","-csv",":memory:","SELECT * FROM tmp;","COMMIT;"]
    yield ["-cmd","CREATE TABLE t(x); INSERT INTO t VALUES (1);","-header",
           "-cmd","BEGIN; INSERT INTO t VALUES(2); SELECT x FROM t;",
           "-quote","-cmd","ROLLBACK;","case.db","SELECT * FROM t;"]
    yield ["-cmd","CREATE TABLE t(x);","-header","-cmd","INSERT INTO t VALUES('alpha');",
           "-cmd","SELECT * FROM absent;","-quote","case.db","SELECT * FROM t;"]
    yield ["-cmd","CREATE TABLE t(x);","-cmd","INSERT INTO t VALUES('alpha');",
           "-header","case.db","SELECT * FROM absent;"]
    yield ["-cmd","CREATE TABLE t(x);","-header","-cmd","INSERT INTO t VALUES('alpha');",
           "-cmd","ATTACH 'aux.db' AS aux;","-csv","case.db",
           "CREATE TABLE aux.q(y); INSERT INTO aux.q SELECT * FROM t; SELECT * FROM aux.q;"]
    yield ["-header","-cmd","CREATE TABLE t(x);","-cmd","INSERT INTO t VALUES(4);",
           "-separator","🍎","-cmd","SELECT x,NULL FROM t;",
           "-newline","END","-nullvalue","none","case.db","SELECT x,NULL FROM t;"]

    for text in [b".bad", b".headers", b"SELECT * FROM absent;", b"SELECT 5+;"]:
        for bail in [[],["-bail"]]:
            yield ["-cmd",before,"-header",*bail,"-csv",":memory:",text]
    for prior in (["-separator","<>"],["-newline","END"],["-nullvalue","n/a"]):
        yield [*prior,"-cmd",before,"-cmd",".mode csv","-cmd",after,
               "-separator","🍎","-newline","\n","-nullvalue","none",":memory:"]
    yield ["-cmd",".headers on","-cmd","SELECT 1 WHERE 0;","-header",":memory:","SELECT 2 WHERE 0;"]
    yield ["-cmd",".headers always","-cmd","SELECT 1 WHERE 0;","-noheader",":memory:","SELECT 2 WHERE 0;"]


def run(exe,args):
    data=b"SELECT 'stdin',2,NULL;\n"
    if isinstance(args[-1],bytes):
        data=args[-1]+b"\n"+data
        args=args[:-1]
    with tempfile.TemporaryDirectory() as td:
        def execute(argv):
            p=subprocess.run([exe,*argv],cwd=td,input=data,
                             capture_output=True,timeout=10)
            return dict(code=p.returncode,stdout=p.stdout,stderr=p.stderr,
                        files={f.name:f.read_bytes() for f in Path(td).iterdir() if f.is_file()})
        result=execute(args)
        if "case.db" in result["files"]:
            result["restart"]=execute(["case.db","SELECT * FROM t;"])
        if "aux.db" in result["files"]:
            result["restart_aux"]=execute(["aux.db","SELECT * FROM q;"])
        return result


def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    report=[]
    for args in cases():
        x,y=[run(exe,args) for exe in (a,b)]
        diff=sorted(k for k in x.keys() | y.keys() if x.get(k)!=y.get(k))
        if diff:
            print(args,diff,repr(x.get(diff[0]))[:140],repr(y.get(diff[0]))[:140])
        report.append(dict(args=[x for x in args if isinstance(x,str)],differences=diff,
                           stdin_prefix=args[-1].decode() if isinstance(args[-1],bytes) else None))
    # The pinned shell rejects these two BloodLite aliases. Preserve the
    # existing aliases separately from the identical-argv oracle tests.
    aliases=0
    for alias in ("-headers","-noheaders","--headers","--noheaders"):
        for args in ([alias,"-cmd","SELECT 1;",":memory:","SELECT 2;"],
                     ["-cmd","SELECT 1;",alias,":memory:","SELECT 2;"]):
            assert run(b,args)==run(b,[opt[:-1] if opt==alias else opt for opt in args])
            aliases+=1
    print(f"{aliases} BloodLite alias checks passed")
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+"\n")
    passed=sum(not row["differences"] for row in report)
    print(f"{passed}/{len(report)} exact startup command orderings")
    return int(passed != len(report))


if __name__=="__main__":
    raise SystemExit(main())
