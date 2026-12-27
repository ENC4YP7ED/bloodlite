#!/usr/bin/env python3
"""Verify shuffled VALUES lists against the pinned shell, with restart, errors and rollback."""
import compare
import reopen_check


def script(rows):
    return "INSERT INTO items VALUES " + ",".join(
        f"({k},'row-{k}',{7*k})" for k in rows
    ) + ";"


def histories():
    for width in (512, 1024, 4096, 65536):
        for size in (18, 83, 257):
            setup = f"PRAGMA page_size={width}; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);"
            check = ("SELECT count(*),sum(n),min(id),max(id) FROM items; "
                     "SELECT id,label FROM items WHERE id<0 OR id%17=0 ORDER BY id; PRAGMA integrity_check;")
            patterns = [
                ("reverse", list(range(size,0,-1))),
                ("oddeven", list(range(2,2*size+1,2)) + list(range(1,2*size,2))),
                ("scatter", [(37*i)%size - size//2 for i in range(size)]),
                ("late", list(range(1,size+1)) + list(range(-1,-33,-1))),
            ]
            for name,keys in patterns:
                for mode in ("commit","rollback","duplicate"):
                    batch = script(keys + ([keys[len(keys)//3]] if mode=="duplicate" else []))
                    # An aborted statement has to leave a usable file too.
                    end = "ROLLBACK" if mode=="rollback" else "COMMIT"
                    statements = "BEGIN; " + batch + " " + end + ";"
                    steps = [compare.Step(setup), compare.Step(statements), compare.Step(check),
                             compare.Step(script([9999,9998,10000])), compare.Step(check)]
                    yield f"{width}-{size}-{name}-{mode}", steps


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("batch-shuffle", histories(), "batch-shuffle.json"))
