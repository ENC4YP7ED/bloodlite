#!/usr/bin/env python3
"""Check transactions that begin with an empty table and a prepared append."""
import exec_compare


def histories():
    for width in (512,4096,65536):
        for size in (1,17,321,1030):
            setup = [f"xPRAGMA page_size={width}", "xCREATE TABLE t(id INTEGER PRIMARY KEY)",
                     "pINSERT INTO t VALUES(?1)", "xbEgIn"]
            rows = [op for i in range(1,size+1) for op in (f"b{i}", "s", "r")]
            for label, finish in (
                ("commit", ["xCOMMIT"]),
                ("rollback", ["xROLLBACK"]),
                ("snapshot", ["@", "xROLLBACK"]),
                ("save", ["xSAVEPOINT s", "b0", "s", "r", "xROLLBACK TO s", "xRELEASE s", "xCOMMIT"]),
                ("duplicate", ["b1", "s", "r", "xROLLBACK"]),
                ("restart", ["xEND", "xBEGIN", "b2048", "s", "r", "xROLLBACK"]),
                ("ddl", ["xCREATE TABLE extra(v)", "xROLLBACK"]),
                ("nested", ["xBEGIN", "xROLLBACK"]),
            ):
                check = ["@", "b3072", "s", "f", "@", "pSELECT count(*),sum(id) FROM t", "s", "f"]
                yield f"{label}-{width}-{size}", setup + rows + finish + check


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())

