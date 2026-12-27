#!/usr/bin/env python3
"""Compare deterministic prompt formatting, default session state and restarts.

Run under identical LC_ALL/TZ, with SQLITE_PS1 and SQLITE_PS2 unset.
Host /h /H, user /u and home-relative /~ expansion depend on the machine,
and are not tested as portable values. The native CLI host passes no such
identity. A lone /B with no SQL is omitted because our pinned Linux oracle
terminated abnormally on a query containing it. BloodLite returns a safe
empty prompt if no alignment text is present.
"""
from pathlib import Path
import json
import os
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE


def literal(s):
    return "'" + s.replace("'", "''") + "'"


def cases():
    for i, args in enumerate([
        "", "NULL", "1", "'a'", "''", "1.5", "x'616263'", "'x'||char(0)||'z'",
        "'a','x','dir/a.db','extra',4,NULL", "NULL,'test'", "NULL,''", "NULL,NULL,NULL",
        "'/A /v /V /f /C'", "'/f /F',NULL,'a/b.db'", "'/C','SELECT (('",
        "'/f',NULL,':memory:'", "'/f',NULL,''", "'/f',NULL,'a/'", "'/f',NULL,'dir/雪.db'",
    ]):
        for db in ["data.db", ":memory:"]:
            yield f"args-{db}-{i}", ([db], f"SELECT shell_prompt_test({args}),typeof(shell_prompt_test({args}));")
    for i, fmt in enumerate([
        "/A-/v /V", "/f|/F", "/e[32mDB=/f/e[0m", "/C", "/B/C-> ", "left/B/C", "/B/B/C",
        "/mMEM/:FILE/;", "/m/mx/:y/;/:z/;", "/xYES/:NO/;", "/rY/:N/;", "/mX/:Y/:Z/;",
        "/xskip/z/:ok/;", "/xONLY/;tail", "/;foo", "/:foo/;OK", "a//b", "abc/", "/D",
        "/1/2/3/4", "/65/123/012", "/12345", "/41", "A/0B", "/255", "/999", "/n/t/a",
        "π /A 🐍", "quoted'prompt", "/B/C-> ", "/m/f/:/f /V/;",
    ]):
        for file in [":memory:", "dir/file.db"]:
            yield f"format-{file}-{i}", (["data.db"], f"SELECT hex(shell_prompt_test({literal(fmt)},'SELECT ((',{literal(file)}));")
    for i, sql in enumerate(["SELECT (", "SELECT 2;", "SELECT 1", "SELECT '", "SELECT [", 'SELECT "',
        "SELECT " + chr(96), "/*", "--", "SELECT 1 --comment", "SELECT )(", "SELECT (((1)",
        "CREATE TRIGGER t AFTER INSERT ON p BEGIN", "CREATE TRIGGER t AFTER INSERT ON p BEGIN SELECT 1;"]):
        yield f"continuation-{i}", (["data.db"], f"SELECT shell_prompt_test(NULL,{literal(sql)}),shell_prompt_test('/C',{literal(sql)});")
    for i, command in enumerate([
        ".prompt --show", ".prompt --no-color --show", ".prompt --show --no-color", ".prompt --color --show",
        ".prompt 'x' 'y'", ".prompt '/A>' '/B/C>'", ".prompt --no-color 'test' 'next' --show",
        ".prompt 'a' --show", ".prompt 'abc' --no-color --show", ".prompt --no-color --reset --show",
        ".prompt 'a' 'b' --reset --show", ".prompt --", ".prompt --bad", ".prompt abc",
        ".prompt 'x' 'y' 'z'", ".prompt 'abc>' 'more>'", ".prompt '' ''", ".prompt abc>",
        ".p 'a' 'b'", ".pr 'a' 'b'", ".prom 'a' 'b'", ".promp 'a' 'b'",
        ".prompt ABC --show", ".prompt 123 --show", ".prompt foo123 --show", ".prompt aa_bb --show",
        ".prompt abc --show", ".prompt 雪 --show", ".prompt 'x' 'y' --show",
        ".prompt a'' --show", '.prompt "a\\tb" --show', ".prompt -- --bad abc",
        ".prompt -show", ".prompt --no-color --color --show", ".prompt --hard-reset --show",
    ]):
        yield f"settings-{i}", (["data.db"], command + "\nSELECT shell_prompt_test(NULL),shell_prompt_test(NULL,'x');")
    for i, sql in enumerate([
        "SELECT * FROM pragma_function_list WHERE name='shell_prompt_test';",
        "SELECT capable('shell_prompt_test');",
        "SELECT 'row', shell_prompt_test('/f|/xY/:N/;') FROM t;",
        "BEGIN; SELECT shell_prompt_test('/xYES/:NO/;'); ROLLBACK; SELECT shell_prompt_test('/xYES/:NO/;');",
        "SAVEPOINT s; SELECT shell_prompt_test('/xYES/:NO/;'); RELEASE s;",
        "SELECT shell_prompt_test('/f|/F');",
        'SELECT "shell_prompt_test"(' + literal('/f') + ');',
        "INSERT INTO t VALUES(shell_prompt_test('/A-/v')); SELECT * FROM t;",
        "BEGIN; INSERT INTO t VALUES(shell_prompt_test('/A-/v')); ROLLBACK; SELECT * FROM t;",
        "CREATE VIEW p AS SELECT shell_prompt_test('/A'); SELECT * FROM p;",
        "CREATE TABLE u(x, y AS(shell_prompt_test(x)));",
        "CREATE TABLE u(x CHECK(shell_prompt_test(x)));",
        "CREATE INDEX p ON t(shell_prompt_test(x));",
        "SELECT shell_prompt_test('/f',NULL,'abc'),shell_prompt_test('/f');",
        "SELECT shell_prompt_test(NULL,'SELECT 3;');",
    ]):
        yield f"sql-{i}", (["data.db"], sql)
    yield "readonly", (["-readonly","data.db"], "SELECT shell_prompt_test('/rYES/:NO/;');")
    yield "startup", (["-cmd", ".prompt 'NEW' '/B/C'", "data.db"], "SELECT shell_prompt_test(NULL),shell_prompt_test(NULL,'x');")


def main():
    os.environ.pop("SQLITE_PS1", None)
    os.environ.pop("SQLITE_PS2", None)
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
