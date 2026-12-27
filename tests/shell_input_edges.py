#!/usr/bin/env python3
"""Compare shell input boundaries, capture and SQL recovery across restarts."""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE


def cases():
    probes = [
        ".output memory\nSELECT 1;\n.output --show -\n.output --show",
        ".output memory\nSELECT 1;\n.output --show --show",
        ".output memory\nSELECT 1;\n.output --show --error-prefix\n.output --show",
        ".output memory\nSELECT 1;\n.output --show --keep --show\n.output --show",
        ".output f\nSELECT 1;\n.output --show -\nSELECT 2;\n.output\nSELECT 3;",
        ".output memory\n.output --error-prefix heading --keep\n.select foo\n.output --show",
        ".echo on\nSELECT bad; SELECT 1\n+ 2;\nSELECT 5;",
        ".echo on\nSELECT 1; SELECT bad\n+ 4;\nSELECT 5;",
        ".echo on\n   /* unclosed comment\n  closed */\n   SELECT 1;",
        ".echo on\nSELECT 1;\n.unknown select; SELECT 3;\nSELECT 4;",
        ".echo on\nSELECT 1; --foo\nSELECT 2;  \n.select foo",
        ".echo on\n# hello\nSELECT 2;",
        ".echo on\nSELECT 1;\n.echo off; SELECT 5;\nSELECT 2;",
        ".echo on\n.once new.txt\nSELECT 1; /* hi */\nSELECT 2;",
        ".echo on\n.select foo\n.once x; SELECT 1;\nSELECT 2;",
        ".echo on\nSELECT 1;\n.output; SELECT 1;\nSELECT 2;",
        ".echo on\nSELECT 2\nGO\nSELECT 3;",
        ".echo on\nSELECT 2\n/\nSELECT 3;",
        ".echo on\nSELECT 2;\n.once f\n.testcase a\nSELECT 1;\n.check 1\nSELECT 3;",
        ".echo on\nSELECT 2;\n.output f\n.testcase a\nSELECT 1;\n.check 1\nSELECT 3;",
    ]
    for n, body in enumerate(probes):
        yield f"edge-{n}", (["data.db"], body)
    for n, command in enumerate([
        ".unknown arg", ".unknown", ".unknown 'unclosed", ".unknown \"unclosed",
        ".Ω", ".!", ".1", ".#test", ".foo-bar", ". echo_arg", ".QUIT", ".print",
        ".schema", ".echo", ".output", ".once", ".quit", ".testcase", ".;more",
        ".unknown abc /*", ".unknown --", ".unknown $x", ".unknown `broken",
    ]):
        line = command + "; INSERT INTO t VALUES(999);"
        tail = "INSERT INTO t VALUES(8);\nSELECT * FROM t ORDER BY x;"
        yield f"tail-{n}", (["data.db"], line + "\n" + tail)
        yield f"echo-tail-{n}", (["-echo", "data.db"], line + "\n" + tail)
        yield f"argv-tail-{n}", (["data.db", line, "SELECT 4;"], "")
        yield f"startup-tail-{n}", (["-cmd", line, "data.db"], tail)
    for n, body in enumerate([
        "# first\n#second; INSERT INTO t VALUES(999);\nSELECT 2;",
        "SELECT 1;\n-- foo\n# comment\nSELECT 3;", ".once one.txt\n# hash\nSELECT 4;\nSELECT 5;",
        ".print 'unterminated\nSELECT 3;", ".unknown 'unterminated\nSELECT 3;",
        ".unknown /* comment\nSELECT 3;", ".  print hi", ".\"print\" hi", ".  foo bar", ".", ".;",
        "  /* first\n * second */ -- last\n   SELECT 2;", "  /* first */\n   SELECT 4;",
        "SELECT bad; SELECT 1\n+ 2; INSERT INTO t VALUES(999);\nSELECT 4;",
        "SELECT bad; /* foo\n*/ SELECT 1;\nSELECT 5;", "SELECT bad; -- tail\nSELECT 4;",
        "SELECT bad; SELECT 'a;b'\n|| 'c';\nSELECT 4;", ".once f\n.check 1\nSELECT 4;",
        ".bail", ".bail on off", ".bail true", ".changes", ".changes true", ".changes on; SELECT 4;",
        ".output memory\nSELECT 1;\n.output --show --show --keep\n.output --show",
    ]):
        yield f"lexical-{n}", (["data.db"], ".echo on\n" + body + "\nSELECT 7;")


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
