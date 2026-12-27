#!/usr/bin/env python3
"""Compare nested scalar execution against the pinned shell.

Replay the prior statement-order probes first. The pinned planner's output
order on joins without ORDER BY is observable, not guaranteed by SQL.
The stmtrand() sequence is repeatable only for a fixed traversal. No host
entropy or clock-dependent values contribute to the comparison.
"""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_controls import session, CLOSE

SEED = "CREATE TABLE t(x); INSERT INTO t VALUES(4),(5),(6),(7);"
PROBES = [
 "SELECT stmtrand(2),(SELECT stmtrand(9) FROM t LIMIT 1),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) WHERE 0),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) WHERE 1),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) FROM t WHERE x=5),stmtrand();",
 "SELECT stmtrand(3),(SELECT stmtrand(1) UNION ALL SELECT stmtrand(2)),stmtrand();",
 "SELECT stmtrand(1) FROM t WHERE stmtrand(2)>0;",
 "SELECT x,stmtrand(1) FROM t WHERE stmtrand(x)%2=0;",
 "SELECT x,stmtrand(1) FROM t ORDER BY stmtrand(2);",
 "SELECT x,stmtrand(1) FROM t ORDER BY x DESC LIMIT 1;",
 "SELECT x,stmtrand(1) FROM t LIMIT 1 OFFSET 2;",
 "SELECT x,stmtrand(9),sum(stmtrand(2)) OVER() FROM t;",
 "SELECT stmtrand(x),sum(stmtrand(2)) FROM t GROUP BY x;",
 "SELECT stmtrand(x),stmtrand() FROM t WHERE x IN (SELECT stmtrand(4) FROM t);",
 "SELECT x,stmtrand(x),stmtrand() FROM t JOIN (SELECT 1 UNION ALL SELECT 2);",
 "WITH c(a) AS (SELECT stmtrand(23)) SELECT stmtrand(2),a,stmtrand() FROM c;",
 "SELECT stmtrand(1),tryeval('SELECT stmtrand(2)'),stmtrand();",
 "CREATE TABLE u(y); INSERT INTO u VALUES(stmtrand(8)),(stmtrand(9)) RETURNING y,stmtrand();",
 "CREATE TABLE u(y); INSERT INTO u SELECT stmtrand(x) FROM t RETURNING y,stmtrand();",
 "SELECT stmtrand(x) FROM t WHERE x=5;",
 "SELECT stmtrand(42),stmtrand(2) FROM t WHERE rowid=3;",
 "SELECT (SELECT stmtrand(1)) FROM t LIMIT 2;",
 "SELECT (SELECT stmtrand(t.x)),stmtrand() FROM t;",
 "SELECT (SELECT stmtrand(1) AS v),stmtrand() FROM t;",
 "SELECT stmtrand(1),EXISTS(SELECT stmtrand(3) FROM t),stmtrand() FROM t;",
 "SELECT stmtrand(1),stmtrand(stmtrand(2)),stmtrand();",
 "SELECT stmtrand(1),stmtrand(CAST('4' AS BLOB)),stmtrand();",
 "SELECT stmtrand(42),stmtrand(9),stmtrand(),stmtrand(10) FROM t UNION ALL SELECT 0,0,0,0;",
 "SELECT stmtrand(9) AS a FROM t ORDER BY a DESC LIMIT 2;",
 "PRAGMA trusted_schema=ON;CREATE TABLE u(x,y DEFAULT(stmtrand(2))); INSERT INTO u(x) VALUES(2),(3);SELECT * FROM u;",
 "CREATE TEMP TABLE u(y); INSERT INTO u VALUES(stmtrand(9)),(stmtrand()); SELECT * FROM u;",
 "SELECT stmtrand(4),stmtrand(),stmtrand(),stmtrand(),stmtrand(),stmtrand() FROM t;"
]


def cases():
    for i, sql in enumerate(PROBES):
        yield f"plan-{i}", (["data.db"], sql)
    for i, query in enumerate([
        "SELECT stmtrand(5) WHERE 1",
        "SELECT stmtrand(x) AS v FROM t WHERE x > 4",
        "SELECT stmtrand(7) FROM t WHERE 0",
        "SELECT stmtrand(3) FROM t LIMIT 0",
        "SELECT stmtrand(3) FROM t LIMIT 1 OFFSET 2",
        "SELECT stmtrand(3) FROM t LIMIT 3, 10",
        "SELECT stmtrand(3) FROM t WHERE x = 6 LIMIT 1",
        "SELECT stmtrand(3) FROM t AS u WHERE u.x IN (4,7)",
        "SELECT stmtrand(3) FROM t WHERE x = 0 UNION ALL SELECT stmtrand(5)",
        "SELECT stmtrand(3) WHERE 1 UNION ALL SELECT stmtrand(4)",
        "SELECT stmtrand(3) WHERE 0 UNION ALL SELECT stmtrand(4) WHERE 0 UNION ALL SELECT stmtrand(5)",
        "SELECT stmtrand(3) WHERE 0 UNION ALL SELECT stmtrand(4) WHERE 0",
        "SELECT stmtrand(3) FROM t WHERE stmtrand(x)%2=1",
        "SELECT stmtrand(3)+stmtrand() FROM t WHERE x = 7",
        "SELECT stmtrand(3) FROM t WHERE x BETWEEN 5 AND 6",
    ]):
        for j, sql in enumerate([
            f"SELECT stmtrand(2),({query}),stmtrand();",
            f"SELECT x,stmtrand(2),({query}),stmtrand() FROM t;",
            f"SELECT x,stmtrand(2),EXISTS({query}),stmtrand() FROM t;",
            f"SELECT x,CASE WHEN x>5 THEN ({query}) ELSE stmtrand(2) END,stmtrand() FROM t;",
            f"SELECT x,coalesce(x,({query})),stmtrand() FROM t;",
            f"SELECT x,({query}),({query}) FROM t;",
        ]):
            yield f"nested-{i}-{j}", (["data.db"], sql)
    bad = "abs(-9223372036854775808)"
    for i, sql in enumerate([
        f"SELECT CASE WHEN 0 THEN (SELECT {bad}) END;",
        f"SELECT 7 WHERE EXISTS (SELECT {bad} FROM t);",
        f"SELECT 7 WHERE NOT EXISTS (SELECT {bad} FROM t WHERE 0);",
        f"SELECT coalesce(7,(SELECT {bad} FROM t));",
        f"SELECT iif(0,(SELECT {bad} FROM t WHERE x=5),1);",
        f"SELECT EXISTS(SELECT {bad}, x FROM t LIMIT 1);",
        f"SELECT (SELECT 7 UNION ALL SELECT {bad});",
        f"SELECT (SELECT 7 WHERE 0 UNION ALL SELECT {bad});",
        f"SELECT x,CASE WHEN x>5 THEN (SELECT {bad} FROM t) END FROM t;",
        f"SELECT (SELECT {bad} FROM t LIMIT 0);",
        f"SELECT CASE WHEN 0 THEN (SELECT 1 FROM t WHERE {bad}) ELSE 8 END;",
        "SELECT (SELECT x FROM t)='4',typeof((SELECT x FROM t));",
        "SELECT (SELECT x FROM t WHERE x=8),coalesce((SELECT x FROM t WHERE 0),8);",
        "SELECT x,(SELECT y.x FROM t y WHERE y.x=t.x) FROM t;",
        "SELECT x,(SELECT x+3 FROM t LIMIT 1 OFFSET 1) FROM t;",
        "PRAGMA reverse_unordered_selects=ON; SELECT (SELECT x FROM t LIMIT 1);",
        "SELECT (SELECT y FROM t);",
        "SELECT (SELECT x, x FROM t);",
        "SELECT EXISTS(SELECT 1 UNION ALL SELECT 1,2);",
        "SELECT (SELECT x FROM t WHERE x=5 ORDER BY x DESC);",
        "SELECT (SELECT max(x) FROM t);",
        "SELECT (SELECT 'X' COLLATE NOCASE)='x';",
        "SELECT (SELECT zeroblob(4)),(SELECT NULL);",
        "SELECT (SELECT cast(4 as integer))='4';",
        "SELECT (SELECT 'X' COLLATE NOCASE)='x', 'x'=(SELECT 'X' COLLATE NOCASE), ('X' COLLATE NOCASE)='x';",
        "CREATE TABLE c(x TEXT COLLATE NOCASE);INSERT INTO c VALUES('X');SELECT (SELECT x FROM c)='x',x='x',(SELECT x FROM c) COLLATE NOCASE='x' FROM c;",
        "CREATE TABLE c(x TEXT COLLATE NOCASE);INSERT INTO c VALUES('X');SELECT ('x' COLLATE BINARY)=(SELECT x FROM c), ('x' COLLATE NOCASE)=(SELECT x FROM c);",
        "SELECT (SELECT CAST(4 AS INTEGER))='4',(SELECT CAST('04' AS TEXT))=4,(SELECT 4)='4';",
        "SELECT (SELECT 'X' COLLATE NOCASE UNION ALL SELECT 'a')='x';",
        "SELECT (SELECT char(65) COLLATE NOCASE)='a';",
        "SELECT x,stmtrand(1),EXISTS(SELECT stmtrand(x) FROM t WHERE 0),stmtrand() FROM t;",
    ]):
        yield f"semantics-{i}", (["data.db"], sql)

    for i, sql in enumerate([
        "SELECT x,v FROM t JOIN (SELECT 2 AS v UNION ALL SELECT 1);",
        "SELECT x,v,w FROM t JOIN (SELECT 2 AS v, 'a' AS w UNION ALL SELECT 1, 'b') p;",
        "SELECT t.x,p.v FROM t, (SELECT NULL AS v UNION ALL SELECT -1 UNION ALL SELECT 3) AS p;",
        "SELECT t.x,p.v FROM t INNER JOIN (SELECT 'x' AS v UNION ALL SELECT 'y') AS p;",
        "SELECT t.x,p.v FROM t CROSS JOIN (SELECT 2 AS v UNION ALL SELECT 1) AS p;",
        "SELECT t.x,p.v FROM t LEFT JOIN (SELECT 2 AS v UNION ALL SELECT 1) AS p ON x=v;",
        "SELECT t.x,p.v FROM t JOIN (SELECT 4 AS v UNION ALL SELECT 6) AS p ON x=v;",
        "SELECT t.x,p.v FROM t JOIN (SELECT 2 AS v UNION ALL SELECT 1) AS p ORDER BY x,v;",
        "SELECT t.x,p.v FROM t JOIN (SELECT 2 AS v UNION ALL SELECT 1) AS p WHERE x=4;",
        "SELECT t.x,p.v FROM t JOIN (SELECT 2 AS v UNION ALL SELECT 1) AS p ORDER BY v,x DESC LIMIT 3;",
        "SELECT p.v,t.x FROM (SELECT 2 AS v UNION ALL SELECT 1) AS p JOIN t;",
        "SELECT x FROM t JOIN (SELECT 2 AS v UNION ALL SELECT 1 UNION ALL SELECT 0 UNION ALL SELECT 3);",
        "SELECT t.x,p.v FROM t JOIN (SELECT -2 AS v UNION ALL SELECT 1) AS p;",
    ]):
        yield f"join-{i}", (["data.db"], sql)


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
