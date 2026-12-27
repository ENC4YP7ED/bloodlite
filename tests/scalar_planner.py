#!/usr/bin/env python3
"""Check execution of one-table scalar subqueries, EXISTS and unused arms.

These cases compare exit status and both output streams plus every file
after each process closes. Statement-sequence outputs are reproducible for
a pinned traversal, not portable guesses about unspecified query order.
No host entropy or wall-clock values enter the comparisons.
"""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_controls import session

SEED = """CREATE TABLE t(x INTEGER,y TEXT);
INSERT INTO t VALUES(3,'a'),(3,'b'),(4,'b'),(5,'a'),(1,'c');"""
CLOSE = "SELECT * FROM t ORDER BY rowid; PRAGMA integrity_check;"
BAD = "abs(-9223372036854775808)"


def cases():
    for style, extra in enumerate(["", "CREATE INDEX ix ON t(x);", "CREATE INDEX ix ON t(x DESC,y);"]):
        for i, sub in enumerate([
            "SELECT stmtrand(x) FROM t WHERE x=3",
            "SELECT stmtrand(x) FROM t WHERE x=3 ORDER BY x",
            "SELECT stmtrand(x) FROM t ORDER BY rowid DESC",
            "SELECT stmtrand(x) FROM t ORDER BY x",
            "SELECT stmtrand(x) FROM t ORDER BY x DESC LIMIT 1",
            "SELECT stmtrand(x) FROM t WHERE x>1 ORDER BY x LIMIT 1 OFFSET 2",
            "SELECT DISTINCT stmtrand(x) FROM t",
            "SELECT DISTINCT x FROM t ORDER BY x DESC LIMIT 1 OFFSET 2",
            "SELECT sum(stmtrand(x)) FROM t",
            "SELECT max(x)+stmtrand(8) FROM t",
            "SELECT sum(x)+stmtrand(3) FROM t WHERE x>100",
            "SELECT count(*)+stmtrand(42) FROM t",
            "SELECT stmtrand(2) FROM t GROUP BY y",
            "SELECT sum(x)+stmtrand(3) FROM t GROUP BY y HAVING count(*)>=2",
            "SELECT stmtrand(x) FROM t WHERE x=0 UNION ALL SELECT stmtrand(5)",
            "SELECT sum(x)+stmtrand(3) FROM t UNION ALL SELECT stmtrand(8)",
            "SELECT x FROM t ORDER BY stmtrand(1)",
            "SELECT x FROM t ORDER BY y,x LIMIT 1 OFFSET 1",
            "SELECT x FROM t ORDER BY x LIMIT 0",
            "SELECT x FROM t WHERE x=1",
        ]):
            for j, sql in enumerate([
                f"SELECT stmtrand(7),({sub}),stmtrand();",
                f"SELECT stmtrand(7),EXISTS({sub}),stmtrand();",
                f"SELECT x,CASE WHEN x>3 THEN ({sub}) ELSE stmtrand(1) END,stmtrand() FROM t ORDER BY rowid;",
                f"SELECT 7,coalesce(2,({sub})),stmtrand();",
            ]):
                yield f"plan-{style}-{i}-{j}", extra, sql
        for i, sub in enumerate([
            f"SELECT {BAD} FROM t",
            f"SELECT {BAD} FROM t ORDER BY x",
            f"SELECT {BAD} FROM t GROUP BY y",
            f"SELECT {BAD} FROM t GROUP BY y ORDER BY y",
            f"SELECT {BAD}+sum(x) FROM t",
            f"SELECT sum({BAD}) FROM t",
            f"SELECT min(x) FROM t WHERE {BAD}",
            f"SELECT DISTINCT {BAD} FROM t",
            f"SELECT DISTINCT {BAD} FROM t LIMIT 1",
            f"SELECT DISTINCT {BAD} FROM t LIMIT 1 OFFSET 0",
            f"SELECT DISTINCT {BAD} FROM t LIMIT 1 OFFSET 1",
            "SELECT DISTINCT x FROM t LIMIT 1 OFFSET 4",
            f"SELECT x FROM t ORDER BY {BAD}",
            f"SELECT sum({BAD}) FROM t WHERE 0",
            f"SELECT max({BAD}) FROM t LIMIT 0",
            f"SELECT {BAD} FROM t WHERE x=4 UNION ALL SELECT {BAD}",
        ]):
            for j, sql in enumerate([
                f"SELECT EXISTS({sub});",
                f"SELECT CASE WHEN 0 THEN ({sub}) ELSE 99 END;",
                f"SELECT (SELECT 123 UNION ALL {sub});" if "ORDER BY" not in sub and "LIMIT" not in sub else f"SELECT 22 WHERE NOT EXISTS({sub});"
            ]):
                yield f"error-{style}-{i}-{j}", extra, sql
    for i, sql in enumerate([
        f"SELECT (SELECT iif(x=4,{BAD},x) FROM t NOT INDEXED ORDER BY x LIMIT 1);",
        f"SELECT (SELECT iif(x=4,{BAD},x) FROM t INDEXED BY ix ORDER BY x LIMIT 1);",
        "SELECT (SELECT stmtrand(x) FROM t NOT INDEXED ORDER BY stmtrand(2) LIMIT 1),stmtrand();",
        "SELECT (SELECT stmtrand(x) FROM t NOT INDEXED ORDER BY x DESC LIMIT 1 OFFSET 2),stmtrand();",
        "SELECT (SELECT stmtrand(x) FROM t NOT INDEXED ORDER BY rowid DESC LIMIT 1),stmtrand();",
        "SELECT stmtrand(1),(SELECT stmtrand(x) FROM t INDEXED BY ix ORDER BY x),stmtrand();",
        "SELECT stmtrand(1),(SELECT stmtrand(x) FROM t NOT INDEXED ORDER BY x),stmtrand();",
        "SELECT (SELECT x FROM t INDEXED BY ix ORDER BY x DESC LIMIT 1);",
        "SELECT (SELECT x FROM t INDEXED BY nosuchindex);",
        "SELECT (SELECT x FROM t WHERE x=3 OR x=1);",
        "SELECT (SELECT x FROM t WHERE x=1 OR y='b');",
        "SELECT (SELECT count(*) FROM t WHERE x>2);",
        "SELECT (SELECT sum(x) FROM t GROUP BY y ORDER BY sum(x) DESC);",
        "SELECT (SELECT 'X' COLLATE NOCASE FROM t ORDER BY x)='x';",
        "SELECT x, (SELECT y FROM t a WHERE a.x=t.x ORDER BY y) FROM t ORDER BY rowid;",
        "SELECT x, (SELECT sum(x) FROM t a WHERE a.y=t.y) FROM t ORDER BY rowid;",
        "SELECT (SELECT DISTINCT x FROM t LIMIT 1 OFFSET 1);",
        "UPDATE t SET y='q' WHERE x=1; SELECT (SELECT max(x) FROM t);",
        "BEGIN; DELETE FROM t WHERE x=3; SELECT (SELECT sum(x) FROM t); ROLLBACK;",
    ]):
        yield f"extra-{i}", "CREATE INDEX ix ON t(x);", sql


def main():
    ref, product = (Path(s).resolve() for s in sys.argv[1:3])
    reports = []
    for name, extra, sql in cases():
        steps = [(["data.db"], SEED + extra), (["data.db"], sql), (["data.db"], CLOSE)]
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
