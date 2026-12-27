#!/usr/bin/env python3
"""Replay callback-free, single-call SQL and compare all statuses and images."""
import argparse
from pathlib import Path
import tempfile
from exec_compare import trace, build


def requests():
    for width in (1, 2, 4, 17, 128, 511):
        yield [
            "xCREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y INTEGER);",
            "xBEGIN",
            "xINSERT INTO t VALUES "+",".join(
                f"({i},'röw; {i}''s', -{i*25001})" for i in range(1,width+1))+";",
            "xCOMMIT", "@", "xBEGIN",
            "xINSERT INTO t VALUES(NULL,'α',0),(NULL,'b',TRUE)",
            "xROLLBACK", "@", "xINSERT INTO t VALUES(1,'dup',0)", "@",
            "pSELECT count(*),sum(y),max(k) FROM t", "s", "s", "f",
        ]
    for suffix in ("", ";", ";SELECT 1;", " RETURNING x", ",(1,'b',1)", ",(2,'z',2);", " --end"):
        yield ["xCREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT,y INTEGER);",
               "xINSERT INTO t VALUES(1,'it''s;ok',-9)"+suffix, "@",
               "pSELECT count(*),sum(y),max(k) FROM t", "s", "s", "f"]
    for token in ("0", "127", "-128", "32768", "-2147483648", "9223372036854775807",
                  "123_456", "0x1f", "NULL", "TRUE", "FALSE", "1+2", "1.25e2", "?", "'12'"):
        yield ["xCREATE TABLE t(a,b)", "xINSERT INTO t VALUES("+token+",'λ')",
               "pSELECT typeof(a),a,b FROM t", "s", "s", "f", "@"]


def main():
    parser=argparse.ArgumentParser()
    for arg in ("header","library","compat"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    client=Path(__file__).with_name("exec_probe.c").resolve()
    bad=[]
    with tempfile.TemporaryDirectory() as tmp:
        oracle,bl=Path(tmp)/"oracle",Path(tmp)/"blood"
        build(client,args.header,args.library,oracle)
        build(client,args.compat,args.compat/"libbloodlite_compat.a",bl)
        for i,commands in enumerate(requests(),1):
            a,b=trace(oracle,commands),trace(bl,commands)
            if a!=b or a["status"] or not a["files"]:
                bad.append((i,[k for k in a if a[k]!=b[k]]))
    print(i-len(bad),"/",i,"literal execution histories match",bad)
    return int(bool(bad))


if __name__=="__main__":
    raise SystemExit(main())
