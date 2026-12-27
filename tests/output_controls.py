#!/usr/bin/env python3
"""Exercise shell echo, output routing, invalid arguments and restarts.

Run with a pinned external sqlite3 CLI and a matching native profile.
No pipes, editor commands or browser integrations are used.
"""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE


def cases():
    follow = "SELECT 2;\nINSERT INTO t VALUES(6);"
    for cmd in ["output", "once"]:
        for n, tail in enumerate([
            "-", "--", "-not-an-option", "--help", "--error-prefix", "--plain --unknown",
            "x y", "'a b' 'c d'", "one.txt --bogus", "f --unknown other", "a b -not-an-option",
            "one-very-long-output-name extra", '"-"', "'--bad'", "--UNKNOWN", " --bad;   ",
            "--bad; SELECT 5;", "--bad; INSERT INTO t VALUES(999);", 'stdout; SELECT 4;',
            "abc\t--bad", "α -bad", "☃ 雪", "--keep other.txt", "--keep stdout", "--keep memory",
            "--error-prefix wow -", "--error-prefix abc --error-prefix qqq --bogus",
            "-error-prefix '' --bad", "--bom --unknown", "''", '""', "memory extra",
            "memory --unknown", "file.txt --keep second.txt", "a b c", "abc --help", "--k",
        ]):
            yield f"{cmd}-syntax-{n}", (["data.db"], f".{cmd} {tail}\n" + follow)
        for n, tail in enumerate([
            "", "stdout", "off", "stderr", "memory", "--keep", "--show", "--plain", "--bom",
            "-bom", "--bom stdout", "--bom --bom out.txt", "--bom 'new file.txt'", "--bom off",
            "--bom stderr", "--bom memory", "file.txt --bom", "other.txt --keep", "--show --keep",
            "-show -keep", "-plain", "--error-prefix custom", "--error-prefix custom --keep",
            '"a b.txt"', "raw.txt;", "file.txt", "--keep --bom", "--keep --keep",
        ]):
            script = f".{cmd} {tail}\nSELECT 1;\nSELECT 2;\n.output --show\nSELECT 3;"
            yield f"{cmd}-route-{n}", (["data.db"], script)
        for n, tail in enumerate(["-", "one two", "--error-prefix", "--keep name.txt"]):
            command = f".{cmd} {tail}"
            for source, run in [
                ("positional", (["data.db", command, "SELECT 2;"], "")),
                ("startup", (["-cmd", command, "data.db"], follow)),
                ("bail", (["-bail", "data.db"], command + "\n" + follow)),
                ("bail-cmd", (["-bail", "-cmd", command, "data.db"], follow)),
                ("file", (["data.db"], ".output first.txt\n" + command + "\n" + follow)),
                ("once", (["data.db"], ".once first.txt\n" + command + "\n" + follow)),
            ]:
                yield f"{cmd}-{source}-{n}", run
    for cmd in ["o", "on", "onc", "once", "ou", "out", "outp", "outpu", "output", "ONCE", "OUTPUT"]:
        yield f"alias-{cmd}", (["data.db"], "." + cmd + " out.txt\nSELECT 1;\nSELECT 2;\n.output\nSELECT 3;")
    for n, cmd in enumerate([
        ".output --error-prefix marker\n.output -\n.once x y\n.output --error-prefix ''\n.once -",
        ".output memory\nSELECT 1;\n.output --keep --show\nSELECT 2;\n.output --show",
        ".output memory\nSELECT bad;\n.output --show", ".output memory\n.show\n.output --show",
        ".output memory\nSELECT 1;\n.output\n.output --show",
        ".output memory\nSELECT 1;\n.output --show f\nSELECT 2;\n.output",
        ".output memory\nSELECT 1;\n.output --show --bom", ".output off\nSELECT bad;\n.output",
        ".output stderr\nSELECT bad;\nSELECT 6;\n.output", ".output stderr\n.show\n.output",
        ".output f\nSELECT 1;\n.output --keep g\nSELECT 2;\n.output",
        ".output f\n.once --keep\nSELECT 2;\nSELECT 3;", ".output f\n.output --bom",
        ".output f\n.output --keep --bom\nSELECT 2;\n.output",
        ".testcase a\nSELECT 1;\n.output --keep --show\n.check 1",
        ".testcase a\nSELECT 1;\n.output -\n.check --any unknown",
        ".output memory\nSELECT 1;\n.check 1\nSELECT 2;\n.output --show",
        ".output --bogus; SELECT 12;\n.once --bogus; SELECT 8;\n.show",
    ]):
        yield f"redirect-{n}", (["data.db"], cmd + "\n" + follow)
    for n, cmd in enumerate([
        ".e", ".ec", ".ech", ".echo", ".e on", ".ec 1", ".ech yEs", ".echo ON", ".echo 2",
        ".echo off", ".echo true", ".echo false", ".echo -1", ".echo 0x10", ".echo no", ".ECHO on",
        ".echo on;", ".echo on; SELECT 4;", ".echo --help", ".echo on extra", '.echo "on"', ".echo ''",
        ".echo on\n.echo", ".echo on\n.echo OFF", ".echo on\n.echo bogus", ".echo on\n.echo 0",
    ]):
        yield f"echo-switch-{n}", (["data.db"], cmd + "\n.show\n" + follow + "\n.echo off\nSELECT 3;")
    for n, body in enumerate([
        "SELECT 1; select 2;\nSELECT 3\n + 4; -- hi\n    select 7;   ",
        "\n  \n-- hi\n/**/ SELECT 1; --foo\n-- trailing\n", " SELECT 'a\nb';\n --abc\n select 2; /* xyz */\n select 3;",
        "  \t select 1;   select 2;  \n; ; SELECT 4; ;;;\n-- before\nselect 5",
        ".show\n.mode csv\nSELECT 'x';\n.echo off\nselect 4;", ".once f\nSELECT 3;\nselect 4;",
        ".output f\nSELECT 3;\n.output\nselect 4;", ".output f\nSELECT 3;\n.once g\nselect 4;\nselect 5;",
        "select foo; SELECT 2;\nSELECT 3;", "select 1\n  + 1; select 2\n+ 3;\nSELECT 4;",
        " .mode list\nselect 3;\nselect 4;", ".testcase a\nselect 1;\n.check 1\nselect 2;",
        ".print abc\n.echo this\nSELECT 6;", ".bad 2\nSELECT 3;", ".mode off\nselect 3;\n.mode list\nselect 4;",
        "    -- abc\n select 3;\n   -- tail", "/* block */\n SELECT 2;", "   /* block */ SELECT 1;",
        "    \n  \n    SELECT 3;\t \n\n", ".once f\n-- abc\n \nSELECT 1;\nselect 2;",
        ".output f\nSELECT 1;\n.output --bom\nSELECT 2;", ".output memory\nSELECT 1;\n.output --show\nSELECT 2;",
        ".print hi; select 4;\nSELECT 3;", "SELECT 1;\r\n\r\n  SELECT 2;\r",
        "INSERT INTO t VALUES(3);\nINSERT INTO t VALUES(7);\nSELECT * FROM t;",
        "BEGIN;\nINSERT INTO t VALUES(8);\nROLLBACK;\nSELECT * FROM t;",
        ".output off\nSELECT 2;\n.output\nSELECT 3;", ".output stderr\nSELECT 3;\n.output\nSELECT 4;",
        ".output -\n.once other name\nSELECT 2;", ".crlf on\n.once one.txt\nSELECT 2;\nSELECT 3;",
        ".headers on\n.mode csv\nSELECT 'x',char(10);\nSELECT 'y';", "SELECT hex(zeroblob(18000));",
        ".print 'Grüße' 雪\nSELECT '☃';", ".testcase ok\nSELECT 1;\n.check --show 1\n.check 1",
    ]):
        yield f"echo-lines-{n}", (["data.db"], ".echo on\n" + body)
    for n, flags in enumerate([
        ["-echo"], ["--echo"], ["-echo", "-cmd", "SELECT 1;"], ["-cmd", "SELECT 1;", "-echo"],
        ["-cmd", ".echo on", "-cmd", "SELECT 2;"], ["-echo", "-cmd", ".echo off"],
        ["-cmd", ".echo off", "-echo"], ["-echo", "-cmd", ".show"], ["-echo", "-cmd", ".once f"],
        ["-echo", "-csv", "-header"], ["-echo", "-cmd", ".output f"], ["-echo", "-cmd", ".mode json"],
    ]):
        for kind, args, stdin in [
            ("stdin", [], "SELECT 3;\n.show\nSELECT 4;"),
            ("argv", ["  SELECT 3; SELECT 4; ", ".print hi", "SELECT 5;"], ""),
        ]:
            yield f"echo-{kind}-{n}", ([*flags, "data.db", *args], stdin)
    for n, first in enumerate(["", ";", "  ", "SELECT 2;  ", "SELECT 2; --tail",
                               "SELECT 2; /* tail */", "SELECT 2; --comment\nSELECT 3;", "/* blank */"]):
        yield f"once-argv-{n}", (["-echo", "-cmd", ".once f", "data.db", first, "SELECT 4;"], "")
    for n, body in enumerate([
        ".testcase a\nSELECT 1;\n.check <<EOF\n1\nEOF\nSELECT 2;",
        ".once f\nSELECT 2; /* tail */\nSELECT 3;", ".once f\n;\nSELECT 3;",
        ".once f\nSELECT 2; /* comment */ SELECT 4;\nSELECT 3;",
        ".once f\n.once g\nSELECT 2;\nSELECT 3;",
        ".output memory\nSELECT 1;\n.once --keep\nSELECT 2;\nSELECT 3;\n.output --show",
    ]):
        yield f"once-lines-{n}", (["data.db"], ".echo on\n" + body)
    for n, body in enumerate([
        ".crlf off\n.once stderr\nSELECT 2;\n.crlf\nSELECT 3;",
        ".output stderr\nSELECT 2;\n.output\n.crlf\nSELECT 3;",
        ".output stderr\n.crlf on\nSELECT 2;\n.output\n.crlf\nSELECT 3;",
        ".output stderr\n.crlf on\nSELECT 2;\n.output stderr\nSELECT 3;\n.output stdout\n.crlf",
        ".output --bom stderr\nSELECT 2;\n.output stdout\n.crlf",
        ".crlf on\n.once stderr\nSELECT 2;\nSELECT 3;",
        ".output memory\n.crlf\n.output --show\n.crlf",
        ".output stderr\nSELECT hex(zeroblob(6000));\n.output\nSELECT 4;",
    ]):
        yield f"stderr-modes-{n}", (["data.db"], "SELECT 1;\n" + body)
    for n, arg in enumerate(["", "  ", "SELECT 1;\n", ".mode bad", "SELECT 1; --hi\nSELECT 2;", ".echo off"]):
        yield f"echo-positional-{n}", (["-echo", "data.db", arg, "SELECT 6;"], "")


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
