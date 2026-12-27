#!/usr/bin/env python3
"""Check residual free-block bytes after a rowid split and a restart."""
import random
import compare
import reopen_check
from batch_shuffle import script


def cases():
    rng = random.Random(63289)
    for width in (512, 1024, 2048, 4096):
        keys = list(range(10000, 10000 + width))
        setup = f"PRAGMA page_size={width}; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);"
        check = "SELECT count(*),sum(n),min(id),max(id) FROM items; PRAGMA integrity_check;"
        # All original keys use the same 19-byte cell and a 2-byte pointer.
        # The lower key forces a split, leaving scattered unused bytes.
        capacity = (width - 8) // 21
        for trial in range(8):
            rng.shuffle(keys)
            query = "BEGIN; " + script(keys[:capacity] + [9000]) + "COMMIT;"
            yield f"{width}-{trial}", [compare.Step(setup), compare.Step(query), compare.Step(check)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("batch-fragments", cases(), "batch-fragments.json"))
