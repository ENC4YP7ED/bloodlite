#!/usr/bin/env python3
"""Compare .output / .once stream transitions in the selected native CLI profile."""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE


def cases():
    for name, script in [
        ("output-stdout", ".output stdout\n.show"),
        ("output-csv", ".mode csv\n.output new.txt\n.show\n.output\n.show"),
        ("output-reset", ".output\nSELECT 3;"),
        ("once-reset", ".once\nSELECT 3;"),
        ("once-stdout", ".once stdout\nSELECT 3;"),
        ("once-show", '.once "once file.txt"\n.show\n.show'),
        ("once-sql", ".once one.txt\nSELECT 1; SELECT 2;\nSELECT 3;"),
        ("once-error", ".once err.txt\nSELECT bad;\nSELECT 3;"),
        ("once-update", ".once first.txt\nINSERT INTO t VALUES(7);\nSELECT 3;"),
        ("once-empty", ".once empty.txt\nSELECT 2 WHERE 0;\nSELECT 3;"),
        ("output-to-once", ".output log.txt\nSELECT 1;\n.once one.txt\nSELECT 2;\nSELECT 3;"),
        ("consecutive", ".output\nSELECT 3;\n.once one.txt\nSELECT 4;\nSELECT 5;\n.output stdout"),
        ("check-before", ".testcase a\nSELECT 3;\n.check 3\nSELECT 4;\n.output stdout"),
        ("check-after", ".output stdout\nSELECT 3;\n.testcase a\nSELECT 4;\n.check 4\nSELECT 5;"),
        ("nested-lines", ".mode csv\n.output log.csv\nSELECT char(10),char(13);\n.output\nSELECT char(10);"),
        ("resize-prefix", "SELECT hex(zeroblob(20000));\n.output stdout"),
        ("resize-body", ".output stdout\nSELECT hex(zeroblob(20000));"),
    ]:
        yield name, (["data.db"], "SELECT '雪';\n" + script + "\nSELECT 6;")
    for mode in ["list", "csv"]:
        for target in ["once", "output"]:
            for previous in ["on", "off"]:
                reset = "\n.output" if target == "output" else ""
                yield f"{mode}-{target}-{previous}", (["data.db"], (
                    f".mode {mode}\nSELECT 1;\n.crlf {previous}\n.{target} file.txt\n"
                    f"SELECT 2,char(10);{reset}\nSELECT 3;\n.crlf off\nSELECT 4;\n"
                    ".output stdout\nSELECT 5;\n.crlf on\nSELECT 6;\n.output\nSELECT 7;"))
    yield "argv", (["data.db", "SELECT 1;", ".output stdout", "SELECT 2;"], "")
    yield "startup", (["-cmd", "SELECT 1;", "-cmd", ".output stdout", "data.db"], "SELECT 2;")


def main():
    ref, product = (Path(s).resolve() for s in sys.argv[1:3])
    reports = []
    for name, run in cases():
        steps = [(["data.db"], SEED), run, (["data.db"], ".show\n" + CLOSE)]
        differences = []
        with tempfile.TemporaryDirectory() as root:
            work = Path(root) / "live"
            expected = session(ref, work, steps)
            work.rename(Path(root) / "oracle-run")
            actual = session(product, work, steps)
            for n, (left, right) in enumerate(zip(expected, actual)):
                for key in sorted(left.keys() | right.keys()):
                    a, b = left.get(key), right.get(key)
                    if a == b:
                        continue
                    x, y = a or b"", b or b""
                    at = next((i for i, (u, v) in enumerate(zip(x, y)) if u != v), min(len(x), len(y)))
                    differences.append(dict(step=n, field=key, first_byte=at, expected=info(a), actual=info(b)))
                    print(name, n, key, at, x[at:at+32], y[at:at+32])
        reports.append(dict(name=name, steps=steps, differences=differences))
    passed = sum(not r["differences"] for r in reports)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports), passed=passed, cases=reports),
                                               indent=2) + "\n")
    print(f"{passed}/{len(reports)} match")
    return int(passed != len(reports))


if __name__ == "__main__":
    raise SystemExit(main())
