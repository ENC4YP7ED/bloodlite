#!/usr/bin/env python3
"""Compare writes to an existing database whose catalog has recycled overflow pages."""
import argparse
from itertools import product
import json
from pathlib import Path
import tempfile

from deep_catalog import capture


def cases(stress):
    if stress:
        dimensions=product((512,1024),(1,8,18),("NONE","INCREMENTAL"),("drop","delete"),
                           ("plain","unique","primary","composite"),(2,4))
    else:
        dimensions=product((512,1024),(0,6,14),("NONE","INCREMENTAL"),("drop","delete"),
                           ("plain","unique","primary","composite"),(1,))
    for width,n,mode,op,kind,span in dimensions:
        ddl="".join(f"CREATE TABLE s{k}(v);" for k in range(n))
        pages=2*(width//4-7)+10
        seed=(f"PRAGMA page_size={width};PRAGMA auto_vacuum={mode};{ddl}"
              f"CREATE TABLE large(b);INSERT INTO large VALUES(zeroblob({pages*(width-4)}));")
        release="DROP TABLE large;" if op=="drop" else "DELETE FROM large;"
        key=" UNIQUE" if kind in ("unique","composite") else ""
        primary=kind in ("primary","composite")
        suffix=", PRIMARY KEY(a,b)) WITHOUT ROWID" if primary else ")"
        pad="x"*(width*span+250)
        create=f"CREATE TABLE fresh(a TEXT,b INTEGER{key},c TEXT{key} DEFAULT '{pad}'{suffix};"
        name=f"{width}-{n}-{mode}-{op}-{kind}-{span}"
        yield name, [
            seed,
            release,
            create,
            "INSERT INTO fresh VALUES('a',1,'x');SELECT * FROM fresh;",
            "BEGIN;INSERT INTO fresh VALUES('b',2,'y');ROLLBACK;PRAGMA freelist_count;",
            "INSERT INTO fresh VALUES('c',3,'z');",
            "UPDATE fresh SET c='yy' WHERE a='a';",
            "SELECT a,b,c FROM fresh ORDER BY a;PRAGMA integrity_check;PRAGMA page_count;",
        ]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle",type=Path)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--stress",action="store_true",help="Exercise longer spill chains and other catalog widths")
    parser.add_argument("--case",default="")
    parser.add_argument("--defaults",action="store_true",help="Materialize the long default in both table and secondary index")
    args=parser.parse_args()
    pair=args.oracle.resolve(),args.candidate.resolve()
    if pair[0].samefile(pair[1]):
        parser.error("two independent executables required")
    total=steps=0
    failed=[]
    for name,sql in cases(args.stress):
        if args.case not in name:
            continue
        total+=1
        if args.defaults:
            sql=sql[:3]+[
                "INSERT INTO fresh(a,b) VALUES('a',1);SELECT a,b,length(c) FROM fresh;",
                "PRAGMA integrity_check;SELECT length(c) FROM fresh;",
            ]
        with tempfile.TemporaryDirectory() as work:
            for i,statement in enumerate(sql,1):
                steps+=1
                a,b=[capture(exe,Path(work)/f"{k}.db",statement) for k,exe in enumerate(pair)]
                if a[1] or a[2]:
                    raise RuntimeError((name,i,a[:3]))
                if a!=b:
                    x,y=a[3] or b"",b[3] or b""
                    at=next((k for k,(m,n) in enumerate(zip(x,y)) if m!=n),min(len(x),len(y)))
                    item=dict(case=name,step=i,offset=at if x!=y else None,sizes=[len(x),len(y)],
                              expected=x[at:at+12].hex(),actual=y[at:at+12].hex(),
                              reference=repr(a[:3]),candidate=repr(b[:3]))
                    failed.append(item)
                    print(name,i,at,repr(b[1][:80]))
                    break
            else:
                result=capture(pair[0],Path(work)/"1.db","PRAGMA integrity_check;")
                if result!=(b"ok\n",b"",0,b[3]):
                    raise RuntimeError((name,"reference reopen",result[:3]))
    if total==0:
        parser.error("no matching cases")
    print(f"{total-len(failed)}/{total} histories, {steps-len(failed)}/{steps} exact steps")
    if args.report:
        args.report.write_text(json.dumps(dict(histories=total,steps=steps,failures=failed),indent=2)+"\n")
    return int(bool(failed))


if __name__=="__main__":
    raise SystemExit(main())

