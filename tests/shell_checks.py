#!/usr/bin/env python3
"""Check .testcase/.check streams and session state across independent restarts."""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_text_compare import run


def cases():
    cases = [
        ".testcase", ".testcase started\nSELECT 1;", ".check", ".check 1", ".check --help",
        ".testcase\n.check", ".testcase\n.check 1", ".testcase --help\n.check x",
        ".testcase x y", ".testcase --error-prefix", ".testcase name --error-prefix",
        ".testcase --error-prefix=ERR t", ".testcase --error-prefix Q t\n.check\n.check x",
        ".testcase --error-prefix Q t\nSELECT 1;\n.check --any --exact 1",
        ".testcase name --error-prefix X\nSELECT 3;\n.check 3",
        ".testcase \"foo bar\"\n.check x", ".testcase x\nSELECT bad;",
        ".testcase x\nSELECT bad;\n.check --any bad",
        ".testcase x\nSELECT bad;\n.check --show --any bad",
        ".testcase x\n.bad xx\n.check --show --any bad",
        ".testcase x\n.crlf\nSELECT 3;\n.check --show --any 3",
        ".testcase a\nSELECT 1;\n.testcase b\nSELECT 2;\n.check 2",
        ".testcase t\nSELECT 1;\n.check 1\n.check 1",
        ".testcase t\nSELECT 1;\n.check --keep 1\nSELECT 2;\n.check --show \"1 2\"",
        ".testcase t\nSELECT 1;\n.check --show 1\n.check 1",
        ".testcase t\nSELECT 1;\n.check --show 1\nSELECT 3;\n.check --show 1 3",
        ".testcase t\nSELECT 1;\n.check --keep 2\n.check 1",
        ".testcase t\nSELECT 1;\n.check 1\n.testcase tt\nSELECT 2;\n.check 3",
        ".testcase t\nSELECT 1;\n.check 2\n.testcase tt\nSELECT 2;\n.check 3",
        ".testcase t\nSELECT 1;\n.check 1\nSELECT bad;",
        ".testcase XX\n.mode csv\nSELECT 1,2;\n.check --show --any 1",
        ".testcase XX\n.mode list\n.separator | ^\nSELECT 1,2;\n.check 3",
        ".testcase xx\n.output\nSELECT 3;\n.check 3",
        ".testcase T\nINSERT INTO t VALUES(6);\nSELECT sum(x) FROM t;\n.check 10",
        ".testcase T\nBEGIN;\nUPDATE t SET x=x+6;\nSELECT x FROM t;\n.check 10\nROLLBACK;",
        ".testcase T\nBEGIN;\nINSERT INTO t VALUES(1);\nCOMMIT;\nSELECT count(*) FROM t;\n.check 3",
        ".testcase T\nSELECT * FROM t;\n.check --keep --exact \"4\\n\"\n.check --any 4",
        ".testcase T\nSELECT * FROM t;\n.check --keep 4\nSELECT 5;\n.check 4 5",
    ]
    for i, script in enumerate(cases):
        script += "\nSELECT 19;"
        commands = script.splitlines()
        yield f"stdin-{i}", (["data.db"], script)
        yield f"argv-{i}", (["data.db", *commands], "")
        yield f"startup-{i}", ([s for line in commands for s in ("-cmd", line)] + ["data.db", "SELECT 29;"], "")
    for i, opt in enumerate([
        "", '""', "x", "--foo x", "--exact 1", "--show", "--show 1", "1 --show", "--keep 1",
        "--keep 2", "--not 1", "--glob #", "--allglob #", "--any 1", "--any --exact 1",
        '--keep --exact "1\\n"', "-any 1", "-a 1", "-g #", "--g #", "-- 1", "--re 1",
        "--regexp [", '--regexp "("', "--regexp ^1$", "--regexp ^1", '--regexp "^1\\n$"',
        "--show 2", "--show --keep 1\n.check --show 1", '--exact "2\\nX"', '--exact "\\n"',
        '--any "  1  "', '" 1  "', '--allglob " 1 "', '--glob "  1  "', "--bad --show 1",
        "--any --any 1", "--not --not 1", "--not --notglob 1", "--notglob 1", "--nowhere 1",
        "--not --nowhere 1", "--show --show 1", "--any --regexp 1", "--any --nowhere 1",
        "--allglob --glob 1", "--exact 1 --exact", "--glob 2 --not", "--not --regexp [",
        "--show --any --glob 1", "--keep --any --glob 1\n.check 1", "1 --any 2",
        "--exact <<END\n1\nEND", "<<X\n1\nX", "<<X\n1\nXmore",
        "<<END\n1", "<<END\n2\nEND", "--glob <<END\nhi\nworld\nEND",
        "--exact <<Z\nDELETE FROM t;\nZ", "<<END\n1\nEND\nSELECT missing;",
    ]):
        yield f"option-{i}", (["data.db"], ".testcase t\nSELECT 1;\n.check " + opt + "\nSELECT 3;")
    for mode in ("", "glob", "allglob", "notglob", "nowhere", "any", "exact", "regexp"):
        for i, (value, pattern) in enumerate([
            ("-123", "#"), ("+42", "#"), ("1.25", "#.#"), ("123foo", "#foo"),
            ("foo   bar", "foo bar"), ("foo\tbar", "foo bar"), ("a0b", "a#b"),
            ("中文", "??"), ("abc", "[a-c]*"), ("abc", "a?c"), ("foo", "*o"),
            ("101", "^1[0-9]+"), ("A", "[A-Z]"), ("", ""), ("value", "alu"),
            ("A", "A?"), ("  spaced  ", "spaced"), ("1", "* *"),
        ]):
            option = '--' + mode if mode else ''
            script = f'.testcase t\nSELECT \'{value}\';\n.check {option} "{pattern}"\nSELECT 42;'
            yield f"{mode}-{i}", (["data.db"], script)
    for i, pattern in enumerate([r'--exact "\xff\n"', r'--exact "\xfe\n"', r'--exact "�\n"',
                                 r'--exact "a\n"', r'--any "\xff"', r'--glob ?',
                                 r'--notglob ?', '--show --any z', r'--nowhere "\xfe"']):
        yield f"raw-{i}", (["data.db"], ".testcase t\nSELECT CAST(x'ff' AS TEXT);\n.check " + pattern)
    for i, script in enumerate([
        ".check;", ".check 1;   ", ".testcase a b; ", ".testcase a b ",
        ".testcase t\nSELECT 1;\n.check --any --glob 1;  ",
        ".testcase t\nSELECT 1;\n.check --regexp [ ;  ",
        '.testcase t\nSELECT 1;\n.check --regexp "[" --keep\n.check 1',
        '.testcase t\nSELECT 1;\n.check --show --regexp "["\n.check 1',
        '.testcase t\nSELECT 1;\n.check --any "--glob" 1',
        '.testcase "foo" "bar"', '.testcase ""\nSELECT 1;\n.check 1\nSELECT 2;',
        '.testcase t\nSELECT 1;\n.check --any --exact 1\nSELECT 2;\n.check 2',
        '.testcase t\nSELECT 1;\n.check --regexp [\nSELECT 2;\n.check 2',
        '.testcase X\nSELECT 1;\n.output test.txt\nSELECT 2;\n.check 1\nSELECT 4;',
        '.testcase X\nSELECT 1;\n.once test.txt\nSELECT 2;\n.check 1\nSELECT 4;',
        '.testcase t\nSELECT 1;\n.check 1;\nSELECT 3;',
        ".testcase t\nSELECT 1;\n.chec 1", ".testcase x\nSELECT 1;\n.che 1",
        ".testcase t\nSELECT 1;\n.check 1\n.quit",
        ".bail on\n.testcase t\nSELECT bad;\n.check --any bad\nSELECT 8;",
        ".bail on\n.testcase t\nSELECT 8;\n.check 5\nSELECT 8;",
        ".testcase x\nSELECT 1;\n.testcase bad x\nSELECT 3;\n.check --show 3",
        ".testcase t\nSELECT 1;\n.check 1\n.output report.txt\nSELECT 7;",
        ".output report.txt\n.testcase t\nSELECT 1;\n.check 1\nSELECT 7;",
        ".testcase t\n.check --keep\n.print foo\n.check --show foo",
        ".testcase t\nSELECT 1; SELECT bad;\n.check --show --any bad\n.check --any 1",
    ]):
        yield f"session-{i}", (["data.db"], script)

def main():
    a, b = [Path(p).resolve() for p in sys.argv[1:3]]
    reports = []
    for name, step in cases():
        mismatches = []
        steps = [(["data.db"], "CREATE TABLE t(x); INSERT INTO t VALUES(4);"),
                 step, (["data.db"], "SELECT * FROM t; PRAGMA integrity_check;")]
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            for n, command in enumerate(steps):
                got = run(b, Path(right), command)
                ref = run(a, Path(left), command)
                for field in sorted(set(got) | set(ref)):
                    x, y = ref.get(field), got.get(field)
                    if x == y:
                        continue
                    offset = next((k for k, (u, v) in enumerate(zip(x or b"", y or b"")) if u != v),
                                  min(len(x or b""), len(y or b"")))
                    mismatches.append(dict(step=n, field=field, first_byte=offset,
                                           expected=info(x), actual=info(y)))
        reports.append(dict(name=name, steps=steps, differences=mismatches))
        if mismatches:
            print(name, [(d["step"], d["field"], d["first_byte"]) for d in mismatches])
    passed = sum(not r["differences"] for r in reports)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports), passed=passed, cases=reports),
                                               indent=2) + "\n")
    print(f"{passed}/{len(reports)} match")
    return int(passed != len(reports))


if __name__ == "__main__":
    raise SystemExit(main())
