#!/usr/bin/env python3
"""Exercise the first CREATE against a WAL header with no existing schema."""
import argparse, itertools, json, subprocess, tempfile
from pathlib import Path


def cases():
    bodies = [
        ("pk","k TEXT PRIMARY KEY,v","'a',1"),
        ("unique","k TEXT,v UNIQUE","'b',2"),
        ("seq","k INTEGER PRIMARY KEY AUTOINCREMENT,v","NULL,3"),
        ("seq-index","k INTEGER PRIMARY KEY AUTOINCREMENT,v UNIQUE","NULL,'c'"),
        ("plain","k TEXT,v","'d',4"),
    ]
    for width,(tag,body,row),restart in itertools.product((512,1024,4096,65536),bodies,(False,True)):
        start=f"PRAGMA page_size={width};PRAGMA journal_mode=WAL;"
        create=f"CREATE TABLE kv({body});INSERT INTO kv VALUES({row});"
        yield f"{width}-{tag}-{int(restart)}", [
            *([start,create] if restart else [start+create]),
            "PRAGMA journal_mode;SELECT * FROM kv;PRAGMA integrity_check;",
        ]


def step(exe,path,sql):
    p=subprocess.run([exe,path],input=(sql+"\n").encode(),capture_output=True,timeout=20)
    return p.returncode,p.stdout,p.stderr,path.read_bytes() if path.exists() else b""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3",type=Path)
    parser.add_argument("bloodlite",type=Path)
    parser.add_argument("--report",type=Path)
    a=parser.parse_args()
    sources=[a.sqlite3.resolve(),a.bloodlite.resolve()]
    if sources[0].samefile(sources[1]):
        parser.error("two independent executables required")
    total=checks=0
    failed=[]
    for name,statements in cases():
        total+=1
        with tempfile.TemporaryDirectory() as work:
            for i,sql in enumerate(statements):
                checks+=1
                r,c=[step(p,Path(work)/f"{j}.db",sql) for j,p in enumerate(sources)]
                if r[0] or r[2]:
                    raise RuntimeError((name,i,r[:3]))
                if r!=c:
                    off=next((k for k,(x,y) in enumerate(zip(r[3],c[3])) if x!=y),min(len(r[3]),len(c[3])))
                    item=dict(case=name,step=i,offset=off if r[3]!=c[3] else None,
                              oracle=repr(r[:3]),candidate=repr(c[:3]))
                    failed.append(item)
                    print(item)
                    break
    print(f"{total-len(failed)}/{total} histories, {checks-len(failed)}/{checks} exact steps")
    if a.report:
        a.report.write_text(json.dumps(dict(histories=total,steps=checks,failures=failed),indent=2)+"\n")
    return int(bool(failed))


if __name__=="__main__":
    raise SystemExit(main())

