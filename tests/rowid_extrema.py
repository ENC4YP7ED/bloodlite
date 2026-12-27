#!/usr/bin/env python3
"""Check rowid extrema at signed boundaries and across rowid aliases."""
import compare
import reopen_check


def cases():
    ids = [-9223372036854775808, -2147483649, -128, -1, 0, 1, 16383, 16384, 9223372036854775807]
    expressions = (
        "min(k),max(k)", "max(rowid),min(k),max(k),min(_rowid_)",
        "min(oid),sum(n),max(k),count(*)", "min(k),count(k),min(n),max(n),max(k)",
        "max(k),min(k),max(n),min(k),sum(n),min(k)", "sum(n),min(k),max(k)",
        "min(k),max(k) FROM t WHERE n<0", "min(k),max(k) FROM t WHERE k>20",
        "max(k),min(k) FROM t WHERE 0", "min(k),max(k),n FROM t GROUP BY n ORDER BY n",
        "max(n-k),min(n+k)", "max(k),min(k),count(n) FROM t WHERE n IS NOT NULL",
    )
    for size in (512,4096,65536):
        for kind,keys in (("empty",[]),("single",[-1]),("limits",ids),("split",sorted(ids+list(range(128,336))))):
            create = f"PRAGMA page_size={size}; CREATE TABLE t(k INTEGER PRIMARY KEY, n INTEGER);"
            if keys:
                values = ",".join(f"({key},{'NULL' if i%7==3 else i%5-2})" for i,key in enumerate(keys))
                create += f"INSERT INTO t VALUES {values};"
            for j,expr in enumerate(expressions):
                read = "SELECT "+expr+(";" if " FROM " in expr else " FROM t;")
                yield f"{kind}-{size}-{j}",[compare.Step(create), compare.Step(read), compare.Step("PRAGMA integrity_check;")]


if __name__=="__main__":
    raise SystemExit(reopen_check.main("rowid-extrema", cases(), "rowid-extrema.json"))
