#!/usr/bin/env python3
"""Compare two command-line programs byte for byte in isolated directories.

Usage: python3 tests/compare.py /path/to/sqlite3 /path/to/bloodlite [--report report.json]
Each case starts fresh. Every step checks stdout, stderr, exit code and the
database file (including absence). Later steps reopen their own side's file.
No SQL library, text conversion, timestamp fields or absolute paths in reports.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

MEM = ":memory:"
DB = "case.db"


@dataclass(frozen=True)
class Step:
    sql: str
    flags: tuple = ()
    database: str = DB
    stdin: bool = False
    expected_exit: int = 0


def tests():
    def memory(sql, *flags, stdin=False, error=False):
        return [Step(sql, flags, MEM, stdin, int(error))]

    yield "scalar-null", memory("SELECT NULL AS value;")
    yield "scalar-text", memory("SELECT 'A;B' AS semicolon, 'O''Brien' AS apostrophe, '' AS empty;")
    yield "scalar-unicode", memory("SELECT 'βγα', '東京', 'café', '🌙';")
    yield "scalar-numbers", memory("SELECT -2, 0, 1, 2000000000, -9.25, 0.125;", "-quote")
    yield "scalar-boolean", memory("SELECT TRUE, FALSE;")
    yield "scalar-blob", memory("SELECT x'', X'00Ff20', X'414243';", "-quote")
    yield "empty-input", memory("", "-batch", stdin=True)
    yield "stdin-comments", memory("-- first\nSELECT 3; /* preserved */\nSELECT 'x';\n", "-batch", stdin=True)
    yield "multiple-statements", memory("SELECT 1; SELECT 'ok'; SELECT NULL;")
    yield "missing-table-argument", memory("SELECT * FROM absent;", error=True)
    yield "missing-table-options", memory("SELECT * FROM absent;", "-csv", "-header", error=True)
    yield "missing-table-stdin", memory("SELECT * FROM absent;\n", stdin=True, error=True)
    yield "bail-stdin", memory("SELECT 1;\nSELECT * FROM absent;\nSELECT 2;\n", "-bail", stdin=True, error=True)
    yield "continue-stdin", memory("SELECT 1;\nSELECT * FROM absent;\nSELECT 2;\n", stdin=True, error=True)

    records = ("CREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, amount REAL);\n"
               "INSERT INTO t VALUES (1,'a,b',1.25),(2,'O''Neil',NULL),"
               "(3,'a\"b',-2.5),(4,'',0.0),(5,'Zürich',4.5),(6,NULL,NULL);\n")
    for mode in ("list", "csv", "quote", "json", "tabs"):
        yield "output-" + mode, memory(records + "SELECT * FROM t ORDER BY id;", "-" + mode)
        yield "headers-" + mode, memory(records + "SELECT * FROM t ORDER BY id;", "-header", "-" + mode)
    yield "headings-disabled", memory("SELECT 1 AS one;", "-header", "-noheader")
    yield "empty-result", memory("CREATE TABLE t(v); SELECT * FROM t;", "-header", "-csv")
    yield "dot-mode", memory(".headers on\n.mode csv\nSELECT 'a,b' AS col;\n", stdin=True)
    yield "dot-schema", memory("CREATE TABLE t(id INTEGER PRIMARY KEY, item TEXT);\n.schema\n", stdin=True)

    def saved(setup, query="SELECT * FROM t;", flags=("-quote",)):
        return [Step(setup), Step(query, flags)]

    yield "create-empty", saved("CREATE TABLE t(v);")
    yield "create-if-absent", saved("create table if not exists t(id integer primary key, s text);"
                                   "create table if not exists t(a);", "SELECT sql FROM sqlite_schema;")
    yield "catalog", saved("CREATE TABLE t(a); CREATE TABLE u(b TEXT);", "SELECT * FROM sqlite_schema;")
    yield "rowid", saved("CREATE TABLE t(name TEXT); INSERT INTO t VALUES ('A'), ('Z');",
                         "SELECT rowid, name FROM t;")
    yield "integer-primary-key", saved("CREATE TABLE t(id INTEGER PRIMARY KEY, s TEXT);"
                                       "INSERT INTO t VALUES (19,'x'),(-3,'y'),(NULL,'z');")
    yield "blob-and-empty", saved("CREATE TABLE t(b BLOB); INSERT INTO t VALUES (x''),(NULL),(X'7F00AABB');")
    yield "utf8-file", saved("CREATE TABLE t(v TEXT); INSERT INTO t VALUES ('café'),('Ω'),('東京'),('🌙');")
    yield "text-escaping", saved("CREATE TABLE t(v TEXT); INSERT INTO t VALUES ('can''t'),('a,b'),('\"x\"');",
                                 flags=("-csv", "-header"))
    yield "signed-widths", saved("CREATE TABLE t(v INTEGER); INSERT INTO t VALUES " +
                                 ",".join("(%d)" % x for x in (-281474976710657, -2147483649, -8388609,
                                  -32769, -129, -128, -1, 0, 1, 127, 128, 32767, 32768, 8388608,
                                  2147483648, 140737488355328, 9007199254740991)) + ";")
    yield "text-lengths", saved("CREATE TABLE t(v TEXT); INSERT INTO t VALUES " +
                                ",".join("('%s')" % ("a" * n) for n in (0, 1, 57, 58, 127, 128, 255, 511)) + ";")
    yield "numeric-affinity", saved("CREATE TABLE t(i INTEGER, r REAL, v NUMERIC, s TEXT);"
                                    "INSERT INTO t VALUES ('42',5,'-7.5',123),('a',2.75,'001',NULL);")
    yield "mixed-storage", saved("CREATE TABLE t(id INTEGER PRIMARY KEY,s TEXT,n NUMERIC,r REAL,b BLOB);"
                                 "INSERT INTO t VALUES (32,'héllo',-567890123,5.25,x'0102F0');"
                                 "INSERT INTO t VALUES (-3,NULL,0,45,x''); INSERT INTO t VALUES (20000,'xyz',NULL,NULL,NULL);")
    yield "transaction-commit", saved("BEGIN; CREATE TABLE t(x); INSERT INTO t VALUES (1),(2); COMMIT;")
    yield "transaction-rollback", saved("CREATE TABLE t(x); BEGIN; INSERT INTO t VALUES (1); ROLLBACK;")
    yield "readonly-reopen", saved(records, flags=("-readonly", "-json"))
    yield "multiple-opens", [Step("CREATE TABLE t(id INTEGER PRIMARY KEY,v TEXT);"),
                             Step("INSERT INTO t(v) VALUES ('A'),('B');"),
                             Step("SELECT * FROM t ORDER BY id DESC;", ("-header",))]
    yield "duplicate-primary-key", [Step("CREATE TABLE t(id INTEGER PRIMARY KEY); INSERT INTO t VALUES (5);"),
                                    Step("INSERT INTO t VALUES (5);", expected_exit=1),
                                    Step("SELECT * FROM t;")]
    yield "not-null", [Step("CREATE TABLE t(v TEXT NOT NULL);"),
                       Step("INSERT INTO t VALUES (NULL);", expected_exit=1),
                       Step("SELECT * FROM t;")]
    yield "commit-before-error", [Step("CREATE TABLE t(v); INSERT INTO t VALUES ('saved');"
                                       " SELECT * FROM absent;", expected_exit=1), Step("SELECT * FROM t;")]
    yield "arithmetic", memory("SELECT 1+2*3,(8-3)*2,9/2,9%2,1/0,3.5*2;","-quote")
    yield "text-functions", memory("SELECT upper('ada'),lower('BETA'),length('日本語'),hex('é'),'a'||'b';")
    yield "null-functions", memory("SELECT coalesce(NULL,NULL,'ok'),ifnull(NULL,'x'),NULL IS NULL,NULL IS NOT NULL;")
    yield "type-functions", memory("SELECT typeof(123),typeof(1.5),typeof('a'),typeof(NULL),typeof(x'FF');")
    yield "filter-order-limit", memory(records + "SELECT id,label FROM t WHERE amount IS NOT NULL AND amount>=0 ORDER BY amount DESC LIMIT 2 OFFSET 1;")
    yield "distinct", memory("CREATE TABLE t(v); INSERT INTO t VALUES (2),(1),(1),(NULL),(NULL);"
                             " SELECT DISTINCT v FROM t ORDER BY v;", "-quote")
    yield "aggregate", memory("CREATE TABLE t(v); INSERT INTO t VALUES (1),(NULL),(2),(3);"
                              " SELECT count(*),count(v),min(v),max(v),sum(v),avg(v),total(v) FROM t;")
    yield "like-filter", memory(records + "SELECT id FROM t WHERE label LIKE 'A%';")
    yield "insert-tracking", memory(records + "SELECT changes(),last_insert_rowid();")
    yield "update", memory(records + "UPDATE t SET amount=amount+1 WHERE id<=3; SELECT * FROM t;", "-quote")
    yield "delete", memory(records + "DELETE FROM t WHERE id=2 OR amount IS NULL; SELECT * FROM t;", "-quote")
    yield "overflow-record", saved("CREATE TABLE t(v TEXT); INSERT INTO t VALUES ('" + "a" * 8300 + "');",
                                   "SELECT length(v) FROM t;")
    yield "multi-page", saved("CREATE TABLE t(v TEXT); INSERT INTO t VALUES " +
                              ",".join("('hello world %03d')" % n for n in range(310)) + ";",
                              "SELECT count(*),min(v),max(v) FROM t;")


def run(program, root, step, timeout):
    command = [program, *step.flags, step.database]
    data = b""
    if step.stdin:
        data = step.sql.encode("utf-8")
    else:
        command.append(step.sql)
    try:
        proc = subprocess.run(command, input=data, capture_output=True, timeout=timeout, cwd=root)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        code, stdout, stderr = "timeout", exc.stdout or b"", exc.stderr or b""
    path = root / DB
    return {"exit": code, "stdout": stdout, "stderr": stderr,
            "db": path.read_bytes() if path.exists() else None}


def digest(data):
    if data is None:
        return None
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def compare(a, b, step):
    info = {"exit": {"reference": a["exit"], "subject": b["exit"], "expected": step.expected_exit},
            "different": [], "input": "stdin" if step.stdin else "argument"}
    if a["exit"] != b["exit"] or a["exit"] != step.expected_exit:
        info["different"].append("exit")
    for key in ("stdout", "stderr", "db"):
        left, right = a[key], b[key]
        if left == right:
            info[key] = {"both": digest(left)}
            continue
        info["different"].append(key)
        info[key] = {"reference": digest(left), "subject": digest(right)}
        if left is None or right is None:
            info[key]["first_diff"] = "file-presence"
        else:
            at = next((i for i, (x, y) in enumerate(zip(left, right)) if x != y), min(len(left), len(right)))
            info[key].update(first_diff=at, reference_hex=left[at:at+32].hex(), subject_hex=right[at:at+32].hex())
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", help="path to external sqlite3 CLI")
    parser.add_argument("subject", help="path to bloodlite CLI")
    parser.add_argument("--report", type=Path, help="write JSON here instead of stdout")
    parser.add_argument("--case", action="append", help="run a named test, repeatable")
    parser.add_argument("--timeout", type=float, default=10, help="seconds per process")
    args = parser.parse_args()
    programs = []
    for value in (args.reference, args.subject):
        binary = shutil.which(value)
        if not binary:
            parser.error("cannot execute " + value)
        programs.append(str(Path(binary).resolve()))
    cases = dict(tests())
    if args.case and set(args.case) - cases.keys():
        parser.error("unknown test name(s): " + ", ".join(sorted(set(args.case) - cases.keys())))
    report = {"format": 1, "cases": [], "passed": 0, "failed": 0}
    for name, steps in cases.items():
        if args.case and name not in args.case:
            continue
        with tempfile.TemporaryDirectory(prefix="bloodlite-test-") as work:
            roots = [Path(work) / role for role in ("reference", "subject")]
            for root in roots:
                root.mkdir()
            rows = []
            for step in steps:
                ref, subject = [run(binary, root, step, args.timeout)
                                for binary, root in zip(programs, roots)]
                rows.append(compare(ref, subject, step))
            match = all(not step["different"] for step in rows)
            report["passed" if match else "failed"] += 1
            report["cases"].append({"name": name, "pass": match, "steps": rows})
    payload = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if args.report:
        args.report.write_bytes(payload)
        print("{passed} passed, {failed} failed".format(**report))
        for case in report["cases"]:
            if not case["pass"]:
                print("FAIL", case["name"], *[step["different"] for step in case["steps"]])
    else:
        sys.stdout.buffer.write(payload)
    return int(report["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
