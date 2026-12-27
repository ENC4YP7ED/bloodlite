#!/usr/bin/env python3
"""Check page recycling inside multi-row INSERT and across commit or rollback."""
import compare
import reopen_check
from batch_shuffle import script


def cases():
    seed = [(37 * i) % 257 - 128 for i in range(257)]
    setup = "PRAGMA page_size=512; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);"
    check = "PRAGMA page_count; PRAGMA freelist_count; SELECT count(*),sum(n),min(id),max(id) FROM items; PRAGMA integrity_check;"
    # At 45 a three-leaf redistribution frees the final page. The next
    # key creates a third leaf again, pulling it back from the freelist.
    for n in (44,45,46,47,63,64,96,129,257):
        for mode in ("commit", "rollback", "key-conflict"):
            extra = [seed[n//2]] if mode == "key-conflict" else []
            end = "ROLLBACK" if mode == "rollback" else "COMMIT"
            q = "BEGIN; " + script(seed[:n]+extra) + check + end + ";"
            yield f"{n}-{mode}", [compare.Step(setup), compare.Step(q), compare.Step(check)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("batch-reuse", cases(), "batch-reuse.json"))
