#!/usr/bin/env python3
"""Exploratory direct-write probe with reproducible key shuffles. Keep separate from release counts."""
import random
import compare
import reopen_check
from batch_shuffle import script


def cases():
    rng = random.Random(310357)
    for width in (512, 1024, 4096):
        for size in (17, 24, 36, 51, 80, 127, 204, 353):
            for j in range(3):
                keys = list(range(-size // 4, size - size // 4))
                rng.shuffle(keys)
                setup = f"PRAGMA page_size={width}; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);"
                yield f"{width}-{size}-{j}", [compare.Step(setup + " BEGIN; " + script(keys) + "COMMIT;")]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("random-shuffle", cases(), "random-shuffle.json"))
