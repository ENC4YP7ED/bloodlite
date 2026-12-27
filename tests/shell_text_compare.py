#!/usr/bin/env python3
"""POSIX shell text controls and topic lookup, each across independent restarts."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
from open_gaps import info


def cases():
    setup = "CREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT); INSERT INTO t VALUES(2,'blue'),(3,NULL),(5,'中文');"
    close = "SELECT * FROM t ORDER BY id; PRAGMA integrity_check;"
    seed = (["data.db"], setup)
    check = (["data.db"], close)
    for i, word in enumerate(("", "on", "OFF", "1", "0", "yes", "no", "true", "False",
                               "bad", "?", "--help", "on off", "0 1 0", "on --note",
                               "'x y'", '"open', "'open", ";", "; on", "on; select 1;",
                               "/* no end", "ß", "--")):
        dot = ".crlf" + (" " + word if word else "")
        yield f"crlf-input-{i}", [(["data.db"], dot), seed,
                                  (["data.db"], dot + "\n" + close), check]
        yield f"crlf-argv-{i}", [seed, (["data.db", dot, close], ""), check]
        yield f"crlf-cmd-{i}", [seed, (["-cmd", dot, "data.db", close], ""), check]
    for i, dot in enumerate((".crlf;", ".crlf;;", ".crlf;  ", ".crlf; on", ".crlf;select 8;",
                             ".CRLF", ".CrLf on", ".crl", ".cr", ".crlf.x", ".crlfunknown;",
                             ".help crlf;", ".help crlf; select 3;", ".hel crlf;", ".HELP crlf",
                             ".help; x", ".help crlf\nSELECT 7;", ".crlf on\nSELECT 7;")):
        for mode, step in [
            ("stdin", (["data.db"], dot + "\n" + close)),
            ("arg", (["data.db", dot, close], "")),
            ("cmd", (["-cmd", dot, "data.db", close], "")),
            ("bail", (["-bail", "data.db"], dot + "\n" + close))]:
            yield f"syntax-{mode}-{i}", [seed, step, check]
    for i, cmd in enumerate((
        ".crlf\n.crlf on\n.crlf off\n.crlf\n.help crlf",
        ".crlf on\r\n.help crlf\r\n.crlf off\r\nSELECT 1;\r\n",
        ".mode csv\n.headers on\n.crlf on\nSELECT * FROM t;\n.crlf off\nSELECT * FROM t;",
        ".mode list\n.separator : /\n.crlf on\nSELECT * FROM t;\n.crlf\nSELECT * FROM t;",
        ".mode json\n.crlf on\n.help .crlf\nSELECT * FROM t;",
        ".mode off\n.help crlf\n.crlf 1\nSELECT 4;",
        ".once one.txt\n.crlf\nSELECT 1;\n.once two.txt\n.help crlf\nSELECT 2;",
        ".output help.txt\n.help\n.crlf bad\nSELECT * FROM t;\n.output\n.crlf",
        ".bail on\n.crlf bad\n.help unknown\nSELECT 5;",
        "BEGIN;\n.crlf\nINSERT INTO t VALUES(11,'changed');\n.help crlf\nROLLBACK;",
        "BEGIN;\n.crlf on\nINSERT INTO t VALUES(11,'changed');\n.crlf off\nCOMMIT;",
        ".crlf on\nSELECT missing;\n.help crlf\nSELECT 101;",
        ".crlf\n.help wrong\nSELECT missing;\n.crlf",
        ".crlf on\n.help crlf\nUPDATE t SET x='new' WHERE id=2;",
        ".help crlf\n.crlf on\nSELECT 1;\n.crlf off\nSELECT 2;\n.help CRLF",
    )):
        yield f"mixed-{i}", [seed, (["data.db"], cmd), check]
    commands = """auth backup bail cd changes check clone connection crlf databases dbconfig
        dbtotxt diskused dump echo eqp excel exit expert explain filectrl fullschema headers
        help import imposter indexes intck limit lint load log mode nonce nullvalue once open
        output parameter print progress prompt quit read restore safe save scanstats schema
        sha3sum shell stats system tables testcase timeout timer trace version vfsinfo vfslist
        vfsname www""".split()
    patterns = ["", '""', '.', '*', '?', '--all', '-all', '-a', '--', '--help', 'c', 'cr',
                'crl', 'crlf', '.crlf', 'CRLF', '.CRLF', '.crlfx', 'crlf xyz', 'crlf*',
                'c?lf', 'c[ra]', '[.c]r*', 'crlf??', 'rlf', 'RLf', '.rlf', '*crlf*',
                'CRLF?', 'crlf+', 'endings', 'line endings', '"line endings"',
                '"crlf ?on|off?"', "'crlf'", '"crlf"', "'\\r\\n'", 'c*', 'C*', 'mode?',
                '?ode', 'MODE', '*ode', 'auth?', 'schema', 'x', 'db', 'q', 'file',
                'help', 'ON|OFF', 'on|off', '*on|off*', 'not_a_command', 'Ω',
                'www', 'WWW', '" "', '--all crlf']
    for i, topic in enumerate(commands + patterns):
        cmd = (".help " + topic).rstrip()
        yield f"topic-{i}-{topic}", [(["data.db"], cmd), seed, (["data.db", cmd, close], ""), check]


def run(exe, folder, step):
    args, sql = step
    proc = subprocess.run([exe, *args], cwd=folder, input=(sql + "\n").encode() if sql else b"",
                          capture_output=True, timeout=20, env=dict(os.environ, TZ="UTC", LC_ALL="C"))
    return {"stdout": proc.stdout, "stderr": proc.stderr, "exit": str(proc.returncode).encode(),
            **{p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}}


def main():
    a, b = [Path(p).resolve() for p in sys.argv[1:3]]
    reports = []
    for name, steps in cases():
        mismatches = []
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            for n, step in enumerate(steps):
                got = run(b, Path(right), step)
                ref = run(a, Path(left), step)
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
