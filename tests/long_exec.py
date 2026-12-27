#!/usr/bin/env python3
"""Check direct sqlite3_exec literal list parsing, including fallback and rollback."""
import exec_compare


def histories():
    create = ["xCREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT, v INTEGER)"]
    read = ["@", "pSELECT count(*),sum(v),sum(length(label)),max(k) FROM t", "s", "s", "f"]
    for n in (1, 2, 4, 5, 16, 95, 254, 509, 1024):
        rows = [f"({i},'r;{i}''s Δ',{i*7})" for i in range(1, n+1)]
        insert = "xINSERT INTO t VALUES " + ",".join(rows)
        for tag, ops in (
                ("plain", [insert]),
                ("end", [insert+";"]),
                ("lower", ["xi" + insert[2:] + ";  "]),
                ("multi", [insert + "; INSERT INTO t VALUES(-1,'other',0);"]),
                ("rollback", ["xBEGIN",insert,"@","xROLLBACK"]),
                ("commit", ["xBEGIN",insert,"xCOMMIT"]),
                ("duplicate", ["xBEGIN", insert + "," + rows[0], "xCOMMIT"]),
                ("trailing", [insert + ","]),
                ("bad-column", [insert + ",(0)"]),
                ("index", ["xCREATE INDEX ix ON t(v)", insert]),
                ("late", ["xINSERT INTO t VALUES(-7,'before',0)", insert]),
                ("nonmonotone", [insert + ",(-1,'last',1)"]),
                ("retained", ["pSELECT label FROM t WHERE k=?1", "b1", insert, "s", "s", "f"])):
            yield f"{tag}-{n}",create + ops + read
    for length in (127,128,129,255,256,257,4000,8192,16384):
        q = "INSERT INTO t VALUES(1,'',2);"
        text = "a" * (length - len(q))
        yield f"bytes-{length}", create + ["x"+q.replace("''","'"+text+"'")] + read


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
