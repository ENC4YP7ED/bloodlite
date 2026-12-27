#!/usr/bin/env python3
"""Check rowidless root allocation after a spill chain returns to the freelist."""
import argparse
import itertools
import json
from pathlib import Path
import tempfile

from deep_catalog import capture, cases as deep_cases


def cases(stress):
    if not stress:
        for name, sql in deep_cases():
            if name.startswith("trunks-"):
                yield name, sql
        return
    layouts = [
        ("pk", "a TEXT,b INTEGER,c TEXT,PRIMARY KEY(a,b)"),
        ("one", "a TEXT,b INTEGER,c TEXT UNIQUE,PRIMARY KEY(a,b)"),
        ("two", "a TEXT,b INTEGER UNIQUE,c TEXT UNIQUE,PRIMARY KEY(a,b)"),
        ("late", "a TEXT,b INTEGER,c TEXT,PRIMARY KEY(b,a),UNIQUE(c),UNIQUE(a)"),
    ]
    for width, vacuum, secure, (tag, body), release in itertools.product(
            (512, 1024), ("NONE","INCREMENTAL","FULL"), ("OFF","ON","FAST"), layouts, ("drop","delete")):
        # Keep a nonempty live root. More than two full trunk groups are
        # released on each page size, including a non-head trunk at page 5.
        pages = 2 * (width // 4 - 7) + 10
        seed = (f"PRAGMA page_size={width}; PRAGMA auto_vacuum={vacuum};"
                "CREATE TABLE live(x); INSERT INTO live VALUES('kept');"
                "CREATE TABLE large(k INTEGER PRIMARY KEY, b BLOB);"
                f"INSERT INTO large VALUES(1,zeroblob({pages * (width - 4)}));")
        free = "DROP TABLE large;" if release=="drop" else "DELETE FROM large;"
        create = f"CREATE TABLE fresh({body}) WITHOUT ROWID;"
        pragma = f"PRAGMA secure_delete={secure};"
        yield f"{width}-{vacuum}-{secure}-{tag}-{release}", [
            seed,
            pragma + free + "PRAGMA freelist_count;",
            pragma + "BEGIN;" + create + "ROLLBACK;",
            pragma + create + "SELECT name,rootpage FROM sqlite_schema ORDER BY rowid;",
            pragma + "INSERT INTO fresh VALUES('a',1,'x'),('b',2,'y');SELECT * FROM fresh ORDER BY a,b;",
            "SELECT x FROM live;PRAGMA integrity_check;PRAGMA freelist_count;PRAGMA page_count;",
        ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    programs = args.oracle.resolve(),args.candidate.resolve()
    if programs[0].samefile(programs[1]):
        parser.error("two independent executables required")
    total = checks = 0
    failed = []
    for name, steps in cases(args.stress):
        total += 1
        with tempfile.TemporaryDirectory() as work:
            for step, sql in enumerate(steps,1):
                checks += 1
                a,b = [capture(exe,Path(work)/f"{n}.db",sql) for n,exe in enumerate(programs)]
                if a[1] or a[2]:
                    raise RuntimeError((name,step,a[:3]))
                if a!=b:
                    x,y = a[3] or b"", b[3] or b""
                    at = next((k for k,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y)))
                    failed.append(dict(case=name,step=step,sql=sql,offset=None if x==y else at,
                                       size=[len(x),len(y)],expected=x[at:at+12].hex(),
                                       actual=y[at:at+12].hex(),oracle=repr(a[:3]),candidate=repr(b[:3])))
                    print(name,step,at,repr(b[1][:80]))
                    break
            else:
                p = capture(programs[0],Path(work)/"1.db","PRAGMA integrity_check;")
                if p!=(b"ok\n",b"",0,b[3]):
                    raise RuntimeError((name,"oracle reopen",p[:3]))
    print(f"{total-len(failed)}/{total} histories, {checks-len(failed)}/{checks} steps exact")
    if args.report:
        args.report.write_text(json.dumps(dict(histories=total,steps=checks,failures=failed),indent=2)+"\n")
    return int(bool(failed))


if __name__=="__main__":
    raise SystemExit(main())

