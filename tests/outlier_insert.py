#!/usr/bin/env python3
"""Check insertion below a rowid tree's high key through splits and reopens."""
from pathlib import Path
import argparse
import json
import subprocess
import tempfile


def cases(stress):
    if stress:
        for w, counts in ((512,[26,27,28,47,56,70,95,137]),(1024,[52,53,54,93,105,143,170]),
                          (2048,[101,102,103,170,222,271]),(4096,[203,397,398,600,710,880])):
            for n in counts:
                for k in (3,2*(n//3)+1,2*(n//2)+1):
                    yield w,n,k
    else:
        for n in (202,203,204,300,396,397,398,420,500,520):
            for k in (3,163,305):
                yield 4096,n,k


def steps(w,n,k):
    def insert(k,p):
        return f"INSERT INTO t VALUES({k},{p},'qqqqqqqqqq');"
    prefix=f"PRAGMA page_size={w};CREATE TABLE t(k INTEGER PRIMARY KEY,p INTEGER,label TEXT);BEGIN;"
    yield prefix+"".join(insert(2*i,i) for i in range(1,n+1))+"COMMIT;"
    yield "BEGIN;"+insert(k,2048)+f"SELECT p FROM t WHERE k={k};ROLLBACK;"
    yield insert(k,2048)
    yield f"SELECT p FROM t WHERE k={k};"
    yield insert(min(202,n*2),-8)
    yield insert(n*2+1,n)
    yield "SELECT count(*),sum(p),max(k) FROM t;PRAGMA integrity_check;"


def histories(stress,transaction):
    for spec in cases(stress):
        scripts=list(steps(*spec))
        if not transaction:
            yield spec,scripts,5
            continue
        # The duplicate fails after the split. The transaction remains
        # usable, and the next successful append must survive COMMIT.
        for mode in ("OFF","FAST","ON"):
            first=f"PRAGMA secure_delete={mode};"+scripts[0][:-len("COMMIT;")]
            script="\n".join([first,*scripts[2:6],"COMMIT;",scripts[6]])
            yield (*spec,mode),[script],1


def run(exe,path,sql):
    p=subprocess.run([exe,path],input=(sql+"\n").encode(),capture_output=True,timeout=30)
    return p.returncode,p.stdout,p.stderr,path.read_bytes() if path.exists() else b""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle",type=Path)
    parser.add_argument("engine",type=Path)
    parser.add_argument("--report",type=Path)
    parser.add_argument("--stress",action="store_true")
    parser.add_argument("--transaction",action="store_true",help="Keep a transaction open through a duplicate-key error")
    args=parser.parse_args()
    pair=args.oracle.resolve(),args.engine.resolve()
    if pair[0].samefile(pair[1]):
        parser.error("two independent executables required")
    total=checked=0
    failed=[]
    for spec,scripts,error_step in histories(args.stress,args.transaction):
        total+=1
        with tempfile.TemporaryDirectory() as work:
            for index,sql in enumerate(scripts,1):
                checked+=1
                a,b=[run(exe,Path(work)/f"{k}.db",sql) for k,exe in enumerate(pair)]
                if a[0]!=(1 if index==error_step else 0):
                    raise RuntimeError((spec,index,a[:3]))
                if a!=b:
                    x,y=a[3],b[3]
                    at=next((k for k,(m,n) in enumerate(zip(x,y)) if m!=n),min(len(x),len(y)))
                    failed.append(dict(spec=spec,step=index,offset=at if x!=y else None,
                                       size=[len(x),len(y)],expected=x[at:at+12].hex(),
                                       actual=y[at:at+12].hex(),reference=repr(a[:3]),engine=repr(b[:3])))
                    print(spec,index,at,repr(b[2][:75]))
                    break
            else:
                result=run(pair[0],Path(work)/"1.db","PRAGMA integrity_check;")
                if result!=(0,b"ok\n",b"",b[3]):
                    raise RuntimeError((spec,"oracle reopen",result[:3]))
    print(f"{total-len(failed)}/{total} histories, {checked-len(failed)}/{checked} exact steps")
    if args.report:
        args.report.write_text(json.dumps(dict(histories=total,steps=checked,failures=failed),indent=2)+"\n")
    return int(bool(failed))


if __name__=="__main__":
    raise SystemExit(main())

