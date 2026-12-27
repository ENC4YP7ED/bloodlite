#!/usr/bin/env python3
"""Compare main file and restart after a multi-value INSERT crosses leaf ranges."""
import compare
import reopen_check


def histories():
    for width in (512, 1024, 4096, 65536):
        for size in (6, 120, 512):
            setup = f"PRAGMA page_size={width}; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);"
            check = "SELECT count(*),sum(n),min(id),max(id) FROM items; SELECT id,label FROM items WHERE id<0 OR id=20 ORDER BY id; PRAGMA integrity_check;"
            for name, tail in (("lower", [-3]), ("descending", [-1,-2,-3]), ("mixed", [3,5,-2,9998,1,10000]), ("duplicate",[3,5,4])):
                keys = [2*i for i in range(1,size+1)] + tail
                sql = "INSERT INTO items VALUES " + ",".join(f"({k},'key-{k}',{k*11})" for k in keys) + ";"
                for tx in ("commit", "rollback"):
                    statements = "BEGIN; " + sql + " " + tx + ";"
                    steps = [compare.Step(setup), compare.Step(statements), compare.Step(check),
                             compare.Step("INSERT INTO items VALUES(13000,'after',0);"), compare.Step(check)]
                    yield f"{width}-{size}-{name}-{tx}", steps


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("batch-order", histories(), "batch-order.json"))
