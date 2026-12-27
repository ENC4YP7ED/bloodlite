#!/usr/bin/env python3
"""Compare in-memory transactions, including writes through retained statements."""
import exec_compare


def histories():
    init = ["xCREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT)",
            "xINSERT INTO t VALUES(1,'first')", "@"]
    close = ["@", "pSELECT k,x FROM t ORDER BY k", "s", "s", "s", "f", "@"]
    write = "xINSERT INTO t VALUES(2,'second')"
    stmt = "pINSERT INTO t VALUES(?1,'bound')"
    select = "pSELECT x FROM t WHERE k=?1"
    for end in ("COMMIT", "eNd", "rOlLbAcK"):
        finish = "x" + end
        yield "retained-tail-" + end, [
            "xCREATE TABLE a(i INTEGER PRIMARY KEY)", "pINSERT INTO a VALUES(?1)",
            "b1", "s", "r", "xBEGIN", "b2", "s", "r", finish, "b3", "s", "f",
            "@", "pSELECT * FROM a ORDER BY i", "s", "s", "s", "f", "@"]
        for label, before, run, after in (
            ("idle", [], [], []),
            ("idle-no-error", [], ["zEND", "zBEGIN"], []),
            ("idle-retained", [stmt, "b2"], [], ["s", "f"]),
            ("image-first", [], ["@", write, "@"], []),
            ("query-first", [], [select, "b1", "s", "f", write, "@"], []),
            ("retained-read", [select, "b1"], ["s", "f", write, "@"], []),
            ("retained-write", [stmt, "b2"], ["s", "r", "b3", "s", "@"], ["f"]),
            ("bound-first", [stmt], ["b2", "s", "r", "@"], ["b4", "s", "f"]),
            ("bound-duplicate", [stmt, "b1"], ["s", "r", "b2", "s", "f", "@"], []),
            ("literal-first", [], [write, "@"], []),
            ("empty-exec", [], ["x", "x;", write], []),
            ("fail-begin", [], ["xBEGIN", write, "@"], []),
            ("fail-write", [], ["xINSERT INTO t VALUES(1,'duplicate')", write], []),
            ("savepoint", [], ["xSAVEPOINT s", write, "@", "xROLLBACK TO s", "xRELEASE s"], []),
            ("savepoint-twice", [], ["xSAVEPOINT s", write, "xROLLBACK TO s", "@", write, "xROLLBACK TO s", "@"], []),
            ("savepoint-then-write", [], ["xSAVEPOINT s", write, "xROLLBACK TO s", "xRELEASE s", write, "@"], []),
            ("savepoint-delete", [], ["xSAVEPOINT s", "xDELETE FROM t", "xROLLBACK TO s", "@"], []),
            ("failed-batch", [], ["xINSERT INTO t VALUES(2,'ok'),(1,'repeat')", "@"], []),
            ("savepoint-update", [], ["xSAVEPOINT s", "xUPDATE t SET x='change'", "xRELEASE s"], []),
            ("alter", [], ["xALTER TABLE t ADD COLUMN n", "@"], []),
            ("ddl", [], ["xCREATE TABLE w(i INTEGER)", "xINSERT INTO w VALUES(123)", "@"], []),
            ("delete", [], ["xDELETE FROM t", "@"], []),
            ("temp", ["xCREATE TEMP TABLE aux(v)"], ["xINSERT INTO aux VALUES(1)", write], ["pSELECT count(*) FROM aux", "s", "f"]),
            ("fk-enabled", ["xPRAGMA foreign_keys=ON"], [write, "@"], []),
            ("comments", [], ["x/* inner */ SELECT 1;", write], []),
            ("bind-reset", [stmt, "b2"], ["r", "s", "r", "@"], ["f"]),
            ("nested-cycle", [], ["xCOMMIT", "xBEGIN", "xROLLBACK", "xBEGIN", write], []),
            ("previous-commit", ["xBEGIN", write, "xEND"], ["xUPDATE t SET x='changed' WHERE k=2"], []),
        ):
            yield label + "-" + end, init + before + ["xbEgIn"] + run + [finish] + after + close


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
