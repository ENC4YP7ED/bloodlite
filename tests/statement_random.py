#!/usr/bin/env python3
"""Exercise the shell's reproducible statement-scoped test function.

The pinned CLI is the only expected-value source. Each process starts in a
fresh directory, with separate calls to commit, evaluate and reopen the same
database. Compare all files plus stdout, stderr and process exit status.

stmtrand() is unrelated to OS entropy. Its results are ordered by expression
evaluation, which can depend on the selected query plan. These fixtures pin
the shell version and avoid configuration-dependent changes in traversal.
No random() or randomblob() output is asserted.
"""
from pathlib import Path
import json
import random
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE


def cases():
    seeds = [
        "", "0", "1", "2", "3", "7", "123", "1024", "-1", "-2", "NULL",
        "0x12345678", "2147483647", "2147483648", "-2147483648", "4294967295",
        "4294967296", "-4294967296", "9223372036854775807", "-9223372036854775808",
        "1.25", "-123.875", "1.0e40", "-1.0e40", "12e3", "'12e3'", "'-35abc'",
        "'   +4.6'", "'1'||char(0)||'z'", "'雪'", "''", "'0xdead'", "x'3132'", "x''",
        "(2*7-1)", "CAST(4 AS TEXT)", "abs(-42)", "stmtrand(412)",
    ]
    generator = random.Random(355056)
    seeds += [str(generator.randrange(-(2**63), 2**63)) for i in range(96)]
    for i, seed in enumerate(seeds):
        # Long runs expose both delayed carry effects and accidental reseeding.
        calls = [f"stmtrand({seed})"] + [f"stmtrand({n})" if n % 2 else "stmtrand()" for n in range(1,64)]
        yield f"seed-{i}", (["data.db"], "SELECT " + ",".join(calls) + ";\nSELECT " + calls[0] + ";")
    for i, sql in enumerate([
        "SELECT * FROM pragma_function_list WHERE name='stmtrand';",
        "SELECT capable('stmtrand'),typeof(stmtrand(1)),typeof(stmtrand());",
        "SELECT stmtrand(),stmtrand(7),stmtrand(); SELECT stmtrand(7),stmtrand();",
        "SELECT stmtrand(*),stmtrand(1);",
        'SELECT "StMtRaNd"(2),[STMTRAND](),StMtRaNd();',
        "SELECT stmtrand(1,2);\nSELECT stmtrand();",
        "SELECT stmtrand(1),stmtrand(abs(-9223372036854775808));\nSELECT stmtrand(3);",
        "SELECT CASE WHEN 0 THEN stmtrand(1) ELSE stmtrand(2) END,stmtrand();",
        "SELECT coalesce(7,stmtrand(1)),stmtrand(2),stmtrand();",
        "SELECT stmtrand(8),iif(1,stmtrand(),stmtrand()),stmtrand();",
        "VALUES(stmtrand(2)),(stmtrand()),(stmtrand(9));",
        "SELECT stmtrand() UNION ALL SELECT stmtrand(1) UNION ALL SELECT stmtrand();",
        "SELECT x,stmtrand(x),stmtrand() FROM t;",
        "SELECT x,stmtrand(x),stmtrand() FROM t WHERE x>4;",
        "SELECT x,stmtrand(x) AS v FROM t ORDER BY v;",
        "SELECT x,stmtrand(x) AS v FROM t ORDER BY x DESC;",
        "SELECT x FROM t WHERE stmtrand(x)%2=0;",
        "SELECT sum(stmtrand(x)) FROM t;",
        "SELECT group_concat(stmtrand(x)) FROM t;",
        "WITH a(x) AS (VALUES(3),(2),(1)) SELECT x,stmtrand(x) FROM a;",
        "WITH RECURSIVE q(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM q WHERE n<250) SELECT n,stmtrand(n) FROM q;",
        "SELECT stmtrand(2),tryeval('SELECT stmtrand(3)'),stmtrand();",
        "SELECT tryeval('SELECT stmtrand(3)'),stmtrand(2),tryeval('SELECT stmtrand(1)');",
        "SELECT stmtrand(7),hex(sha1_query('SELECT stmtrand(4)')),stmtrand();",
        "SELECT stmtrand(1),(SELECT stmtrand(2)),stmtrand();",
        "INSERT INTO t VALUES(stmtrand(4)),(stmtrand()),(stmtrand()); SELECT * FROM t;",
        "INSERT INTO t SELECT stmtrand(x) FROM t; SELECT * FROM t;",
        "UPDATE t SET x=stmtrand(x); SELECT * FROM t;",
        "UPDATE t SET x=stmtrand(x) RETURNING x;",
        "DELETE FROM t WHERE stmtrand(x)%2=0 RETURNING x;",
        "BEGIN; UPDATE t SET x=stmtrand(x); ROLLBACK; SELECT * FROM t;",
        "BEGIN; SAVEPOINT s; INSERT INTO t VALUES(stmtrand(9)); ROLLBACK TO s; RELEASE s; COMMIT;",
        "BEGIN; INSERT INTO t VALUES(stmtrand(7)); INSERT INTO t VALUES(stmtrand(7)); COMMIT;",
        "CREATE TABLE u(x,y AS(stmtrand(x)));",
        "CREATE TABLE u(x CHECK(stmtrand(x)));",
        "CREATE TABLE u(x DEFAULT(stmtrand())); INSERT INTO u DEFAULT VALUES;",
        "CREATE INDEX r ON t(stmtrand(x));",
        "CREATE INDEX r ON t(x) WHERE stmtrand(2)>0;",
        "CREATE VIEW p AS SELECT stmtrand() AS r; SELECT * FROM p;",
        "PRAGMA trusted_schema=ON; CREATE VIEW p AS SELECT stmtrand(42) AS r; SELECT r,stmtrand() FROM p;",
        "PRAGMA trusted_schema=ON; CREATE TABLE u(x,y AS(stmtrand(x)));",
        "PRAGMA trusted_schema=ON; CREATE INDEX r ON t(stmtrand(x));",
        "PRAGMA trusted_schema=ON; CREATE TABLE u(x DEFAULT(stmtrand(3)),y DEFAULT(stmtrand())); INSERT INTO u DEFAULT VALUES; SELECT * FROM u;",
        "CREATE TABLE u(x); CREATE TRIGGER tr AFTER INSERT ON t BEGIN INSERT INTO u VALUES(stmtrand(1)); END; INSERT INTO t VALUES(3);",
        "CREATE TABLE u(x); CREATE TRIGGER tr AFTER INSERT ON t WHEN stmtrand(2) BEGIN INSERT INTO u VALUES(1); END; INSERT INTO t VALUES(3);",
        "PRAGMA trusted_schema=ON; CREATE TABLE u(x); CREATE TRIGGER tr AFTER INSERT ON t BEGIN INSERT INTO u VALUES(stmtrand(1)),(stmtrand()); END; INSERT INTO t VALUES(3),(4) RETURNING stmtrand(2); SELECT * FROM u;",
        "PRAGMA trusted_schema=ON; CREATE TABLE u(a,b); CREATE TRIGGER tr AFTER INSERT ON t WHEN stmtrand(2) BEGIN INSERT INTO u VALUES(stmtrand(1),stmtrand()); INSERT INTO u VALUES(stmtrand(7),stmtrand(8)); END; INSERT INTO t VALUES(3),(4) RETURNING stmtrand(2); SELECT * FROM u;",
        ".parameter set :seed 99\nSELECT stmtrand(:seed),stmtrand();",
        ".mode json\nSELECT x,stmtrand(x) AS v FROM t;",
        ".mode csv\nSELECT x,stmtrand(x) AS v FROM t;",
    ]):
        yield f"scope-{i}", (["data.db"], sql)
    for i, sql in enumerate([
        "SELECT x,stmtrand(1),(SELECT stmtrand(2)),stmtrand() FROM t;",
        "SELECT x,stmtrand(1),(SELECT stmtrand(x)),stmtrand() FROM t;",
        "SELECT x,(SELECT stmtrand(9)) AS a,(SELECT stmtrand(8)) AS b,stmtrand() FROM t;",
        "SELECT x,CASE WHEN x>4 THEN (SELECT stmtrand(3)) ELSE stmtrand(2) END,stmtrand() FROM t;",
        "SELECT CASE WHEN 0 THEN (SELECT stmtrand(7)) ELSE stmtrand(3) END,stmtrand();",
        "SELECT EXISTS(SELECT stmtrand(9)),stmtrand(2);",
        "SELECT stmtrand(8),EXISTS(SELECT stmtrand(3) AS v),stmtrand();",
        "SELECT stmtrand(8),(SELECT stmtrand(3)+stmtrand() AS v),stmtrand();",
        "SELECT stmtrand(3),coalesce(2,(SELECT stmtrand(7))),stmtrand();",
    ]):
        yield f"scalar-{i}", (["data.db"], sql)
    yield "readonly", (["-readonly","data.db"], "SELECT x,stmtrand(x) FROM t;")
    yield "argv", (["data.db","SELECT stmtrand(12),stmtrand();","SELECT stmtrand(1);"], "")
    yield "startup", (["-cmd","SELECT stmtrand(2);","data.db"], "SELECT stmtrand(12),stmtrand();")


def main():
    ref, product = (Path(s).resolve() for s in sys.argv[1:3])
    reports = []
    for name, run in cases():
        steps = [(["data.db"], SEED), run, (["data.db"], "SELECT stmtrand(),stmtrand(1);\n" + CLOSE)]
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
