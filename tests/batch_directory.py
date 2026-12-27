#!/usr/bin/env python3
"""Check rowid directory movement with an existing table and restart."""
import compare
import reopen_check


def put(keys):
    return "INSERT INTO t VALUES " + ",".join(
        f"({key},'cell-{index}',{index})" for index, key in enumerate(keys)
    ) + ";"


def cases():
    seed = [-200, -2, 0, 1, 126, 128, 16383, 16385, 2147483648]
    small = [2, -4, 16384, 2147483647, 127, -1, 3, 125, -257, 2147483649, 4]
    check = "SELECT id, label, n FROM t ORDER BY id; PRAGMA integrity_check;"
    for width in (512, 1024, 4096, 65536):
        setup = f"PRAGMA page_size={width}; CREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, n INT);"
        for name, keys in (
            ("shuffle", small),
            ("repeat-in-list", small + [2]),
            ("repeat-original", small + [16383]),
            ("wide-keys", [-(2**60), 2**59, 2**60, -(2**59), 2**56-1, 2**56]),
            ("beyond-first-leaf", list(range(20001, 20201)) + [10057, 20202, -3, 20201]),
        ):
            for rollback in (False, True):
                stop = "ROLLBACK;" if rollback else "COMMIT;"
                yield f"{width}-{name}-{stop[:-1]}", [
                    compare.Step(setup + put(seed)),
                    compare.Step("BEGIN;" + put(keys) + stop),
                    compare.Step(check),
                ]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("batch-directory", cases(), "batch-directory.json"))
