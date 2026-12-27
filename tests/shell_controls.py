#!/usr/bin/env python3
"""Compare .show and .parameter, including file identity through restarts."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
from open_gaps import info

MODES = "list csv json quote tabs column box markdown table line html insert ascii qbox tcl off".split()
SEED = "CREATE TABLE t(x INTEGER); INSERT INTO t VALUES(4),(5);"
CLOSE = "SELECT * FROM t ORDER BY x; PRAGMA integrity_check;"


def cases():
    for db in ["data.db", "./data.db", "store with spaces.db", "Ω雪.sqlite", "{absolute}", ":memory:"]:
        yield "path-" + db, [
            ([db], ".show"),
            ([db], SEED),
            ([db], ".show\n.databases\nPRAGMA database_list;\n.show"),
            ([db], ".show\nSELECT count(*) FROM sqlite_schema; PRAGMA integrity_check;"),
        ]
    for i, script in enumerate([
        ".da", ".dat", ".data", ".datab", ".databa", ".databas", ".database", ".databases",
        ".databases arg", ".databases --help", ".databases;", ".databases; select 4;",
        ".param init", ".param clear", ".param list", ".param unset :x", ".param invalid",
        ".param set :x 7\n.param clear", "CREATE TEMP TABLE tt(x);\nDROP TABLE tt;",
        "ATTACH ':memory:' AS extra;", "ATTACH 'aux.db' AS aux;\nCREATE TABLE aux.q(s);",
    ]):
        yield f"databases-{i}", [(["data.db"], script + "\n.databases\nPRAGMA database_list;\n.show"),
                                  (["data.db"], ".databases\nPRAGMA database_list;")]
    yield "readonly-catalog", [(["data.db"], SEED), (["-readonly","data.db"], ".param init\n.databases\nPRAGMA database_list;\n.show")]
    yield "no-filename", [([], ".show\nSELECT 3;"), ([], ".sho")]
    for mode in MODES:
        for i, initial in enumerate(["", ".headers on\n", ".headers off\n", ".headers always\n",
                                     ".mode csv\n", ".mode tcl\n",
                                     '.width 3 -8 0 4\n.nullvalue none\n.separator "::" "!!"\n']):
            script = initial + ".mode " + mode + "\n.show"
            yield f"mode-{mode}-{i}", [(["data.db"], SEED), (["data.db"], script),
                                       (["data.db"], ".show\n" + CLOSE)]
    for i, script in enumerate([
        ".show", ".sho", ".show;", ".sho;  ", ".show off", ".show a b", ".SHOW", ".SHO",
        ".show; select 4;", ".show; on", ".show --help", ".show x\nSELECT 3;",
        ".width 0 0 1 -2 0", ".width 3 -8 3\n.width 1", ".width 3 -8\n.width",
        ".width 9999999 -200000 001 08 foo 12", ".width 4.3 7", ".width 12,a,6",
        ".width -3 0 0 2\n.mode --reset", ".mode column --widths 3,8,-2,0",
        ".mode column --title on --null X --colsep px --rowsep test",
        ".mode json --null X --colsep @ --rowsep Y", ".mode tcl --title on",
        ".headers always\n.mode column\n.width 10 14", ".mode csv\n.separator ::",
        '.mode csv\n.separator "" ""', '.mode insert mytab', '.mode qbox\n.mode off',
        '.mode json\n.mode off', '.mode insert\n.nullvalue foo\n.mode list',
        r'.separator "\t" "\n"', r'.separator \t \n', r".nullvalue '\n'",
        r'.nullvalue \n', r'.nullvalue "\a\b\e\f\n\r\t\v"', r'.nullvalue "\x01\x1f\x7f ü \" \\ end"',
        '.nullvalue "a;b"', '.nullvalue "x y"', '.separator "  " "  "',
        '.explain on', '.explain off', '.explain no', '.explain 0', '.explain 1', '.explain xyz',
        '.explain off\n.explain auto', '.headers true', '.headers yes', '.headers ON\n.mode column',
        '.once "once file.txt"', '.output "out file.txt"', '.output stdout',
        '.mode csv\n.output new.txt\n.show\n.output', '.changes on', '.bail on',
        '.testcase view\n.show\n.check --any filename:', '.crlf on',
    ]):
        yield f"settings-{i}", [(["data.db"], script + "\n.show"), (["data.db"], ".show")]
    for i, opts in enumerate([
        ["-header"], ["-noheader", "-column"], ["-column"], ["-json"],
        ["-csv", "-separator", "@", "-newline", "!", "-nullvalue", "x"],
        ["-header", "-cmd", ".mode box"], ["-cmd", ".mode csv", "-cmd", ".show", "-column"],
        ["-cmd", ".headers off", "-cmd", ".show", "-json"],
        ["-batch", "-list"], ["-separator", "/"], ["-newline", ""], ["-nullvalue", "N/A"],
        ["-quote", "-cmd", ".show"], ["-cmd", ".width 3 -7", "-cmd", ".mode column"],
    ]):
        yield f"options-{i}", [([*opts, "file.db", ".show"], ""), (["file.db", ".show"], "")]
    for i, command in enumerate([
        ".parameter", ".param", ".par", ".par init", ".para set :x 7", ".param set :x 5",
        ".parame set :x 7", ".paramet set :x 7", ".paramete set :x 7", ".parameter set :x 7",
        ".parameters set :x 7", ".PARAMETER set :x 7", ".Parameter set :x 7",
        ".param set :x", ".param set :x 1 2", ".param unset :x bad", ".param clear bad",
        ".param unset", ".param list", ".param list foo", ".param init;", ".param init a",
        ".param clear", ".param unset :x", ".param i", ".param in", ".param INIT",
        ".param se :x 1", ".param SET :x 3", ".param --help", ".param ?", ".param invalid",
        ".param set :x 1; select 4;", ".param set :x 1;select", ".param set :x 1;",
    ]):
        follow = "SELECT :x,changes(),total_changes();"
        for name, step in [
            ("stdin", (["data.db"], command + "\n" + follow)),
            ("arg", (["data.db", command, follow], "")),
            ("startup", (["-cmd", command, "data.db", follow], "")),
            ("bail", (["-bail", "data.db"], command + "\n" + follow)),
            ("bail-cmd", (["-bail", "-cmd", command, "data.db", follow], "")),
            ("memory", ([":memory:"], command + "\n" + follow)),
        ]:
            yield f"parameter-{name}-{i}", [step, (["data.db"], "SELECT :x; PRAGMA integrity_check;")]
    for i, raw in enumerate([
        "1+2", "11", "-20", "0xAA", "NULL", "true", "1.5", "1e2", "1|2", "3,4",
        "(4+5)", "'foo bar'", '"hello world"', '"\'hello world\'"', '"upper(\'abc\')"',
        '"x\'AaBb\'"', "x'Ab12'", '0xFFFFFFFFFFFFFFFF', "'null'", "'42'", '"  abc "',
        '"   "', "''", '""', '"\\t"', '\\t', '"\\n"', '"foo\\\"bar"', '"\\x41"', "'a\\n'",
        '":x"', ':y', '?1', '@y', '$x', '?', '-', '--', '--hi', '1;', '1;select',
        '"1; SELECT 5;"', '"5 -- comment"', '"(SELECT 7)"', '"1 +"', '"1 2"', '"1 + 2"',
        'abc', 'hello.world', 'foo-bar', '"quote(\'now\')"', '"abs(-123)"',
        '"zeroblob(4)"', '"json(123)"', '"printf(\'%02x\',12)"', '"1/0"', '"typeof(:y)"',
        '"(SELECT sum(x) FROM t)"', '"(SELECT x FROM t ORDER BY x LIMIT 1)"',
        '"(SELECT count(*) FROM temp.sqlite_parameters)"', '"abs(-9223372036854775808)"',
    ]):
        script = '.param set :x 5\n.param set :y 4\n.param set ?1 2\n.param set :x ' + raw
        script += '\n.param list\nSELECT typeof(:x),quote(:x);\nINSERT INTO t VALUES(:x);'
        yield f"value-{i}", [(["data.db"], SEED), (["data.db"], script), (["data.db"], CLOSE)]
    for i, script in enumerate([
        ".param set :a 5\n.param set :b :a\n.param list", ".param set :a 5\n.param set :b ':a+1'\n.param list",
        ".param set :x 3\n.param set :x \"(SELECT value+1 FROM temp.sqlite_parameters WHERE key=':x')\"\n.param list",
        ".param set :x 1\n.param unset :x bad\n.param list", ".param set :x 1\n.param clear bad\n.param list",
        ".param set :x 1\n.param set :x 2 3\n.param list", ".param set :x 1\n.param set :x abc;\n.param list",
        ".param set '' 2\n.param list", ".param set '' 2\n.param set :k 3\n.param list",
        ".param set :é 1\n.param set :x 2\n.param set :中文 6\n.param list",
        ".param set :a 1\n.param set :xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx 2\n.param list",
        ".param set ?1 42\n.param set :b ?\n.param list",
        ".param set :x 5\nBEGIN;\n.param set :x 7\nROLLBACK;\n.param list",
        ".param set :x 4\nSAVEPOINT s;\n.param unset :x\nROLLBACK TO s;\nRELEASE s;\n.param list",
        ".param init\nSELECT sql FROM temp.sqlite_schema;\n.param clear\nSELECT count(*) FROM temp.sqlite_schema;",
        ".param set :x 1\nUPDATE temp.sqlite_parameters SET value=9;\nSELECT :x;",
        ".param set :x 17\nINSERT INTO t VALUES(:x);\n.param clear\nSELECT :x;",
    ]):
        yield f"sequence-{i}", [(["data.db"], SEED), (["data.db"], script), (["data.db"], CLOSE)]


def session(exe, wd, steps):
    wd.mkdir()
    observations = []
    for args, sql in steps:
        argv = [str(wd / "absolute.db") if s == "{absolute}" else s for s in args]
        p = subprocess.run([exe, *argv], cwd=wd, input=(sql + "\n").encode() if sql else b"",
                           capture_output=True, timeout=20,
                           env=dict(os.environ, TZ="UTC", LC_ALL="C", HOME=str(wd.parent)))
        observations.append({"stdout": p.stdout, "stderr": p.stderr, "exit": str(p.returncode).encode(),
                             **{f.name: f.read_bytes() for f in wd.iterdir() if f.is_file()}})
    return observations


def main():
    a, b = [Path(p).resolve() for p in sys.argv[1:3]]
    reports = []
    for name, steps in cases():
        mismatches = []
        # Identical working directory spelling is observable through PRAGMA
        # database_list. Archive the first run's directory before replaying.
        with tempfile.TemporaryDirectory() as root:
            work = Path(root) / "live"
            expected = session(a, work, steps)
            work.rename(Path(root) / "oracle-run")
            actual = session(b, work, steps)
            for n, (ref, got) in enumerate(zip(expected, actual)):
                for field in sorted(set(got) | set(ref)):
                    x, y = ref.get(field), got.get(field)
                    if x == y:
                        continue
                    offset = next((k for k, (u, v) in enumerate(zip(x or b"", y or b"")) if u != v),
                                  min(len(x or b""), len(y or b"")))
                    mismatches.append(dict(step=n, field=field, first_byte=offset,
                                           expected=info(x), actual=info(y)))
                    print(name, n, field, offset, repr((x or b'')[offset:offset+55]),
                          repr((y or b'')[offset:offset+55]))
        reports.append(dict(name=name, steps=steps, differences=mismatches))
    passed = sum(not r["differences"] for r in reports)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports), passed=passed, cases=reports),
                                               indent=2) + "\n")
    print(f"{passed}/{len(reports)} match")
    return int(passed != len(reports))


if __name__ == "__main__":
    raise SystemExit(main())
