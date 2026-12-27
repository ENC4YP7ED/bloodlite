#!/usr/bin/env python3
"""Compare shell output functions, plain/quoted values, rows, errors, redirected files and restart."""
from pathlib import Path
import json
import os
import sys
import tempfile
from open_gaps import info
from shell_controls import session, SEED, CLOSE, MODES


def cases():
    atoms=["NULL","0","1","-1","9223372036854775807","-9223372036854775808","1.5","-0.0","1e-4","''",
           "'foo'","'a b'","'x|y'","'a'||char(10)||'b'","'a'||char(0)||'b'","'雪Ω'","char(9)","x'4142'","x'410042'","x''","x'FF48'"]
    for i,atom in enumerate(atoms):
        for j,term in enumerate(["shell_putsnl({})","typeof(shell_putsnl({}))","quote(shell_putsnl({}))","shell_putsnl(shell_putsnl({}))"]):
            yield f"value-{i}-{j}",(["data.db"],f"SELECT 'a',{term.format(atom)},'b';")
    for mode in MODES:
        for i,tail in enumerate([""," FROM t"," FROM t ORDER BY x DESC"]):
            prefix=".headers on\n.mode "+mode+"\n"
            yield f"mode-{mode}-{i}",(["data.db"],prefix+"SELECT shell_putsnl("+("x" if i else "'abc'")+") AS a"+tail+";")
    for i,sql in enumerate([
        "SELECT shell_putsnl(1),SHELL_PUTSNL(2);",
        "SELECT shell_putsnl('abc') AS foo WHERE false;",
        "SELECT CASE WHEN x=4 THEN shell_putsnl('y') ELSE shell_putsnl('n') END FROM t;",
        "SELECT x,shell_putsnl(x*x) FROM t;",
        "SELECT shell_putsnl(x) FROM t LIMIT 1 OFFSET 1;",
        "SELECT shell_putsnl(x) FROM t WHERE x<4;",
        "SELECT shell_putsnl(1) UNION ALL SELECT shell_putsnl(2);",
        "SELECT shell_putsnl(1) UNION SELECT shell_putsnl(2);",
        "SELECT shell_putsnl(x) FROM t ORDER BY rowid;",
        "SELECT SUM(shell_putsnl(x)) FROM t;",
        "SELECT shell_putsnl(sum(x)) FROM t;",
        "SELECT 'left'; SELECT shell_putsnl('center'); SELECT 'right';",
        "SELECT shell_putsnl();","SELECT shell_putsnl(1,2);",
        "SELECT shell_putsnl(x) FROM missing;",
        "SELECT shell_putsnl('start'),abs(-9223372036854775808);",
        "SELECT shell_putsnl(x), abs(CASE x WHEN 4 THEN 4 ELSE -9223372036854775808 END) FROM t;",
        "SELECT * FROM pragma_function_list WHERE name='shell_putsnl';",
        "BEGIN; INSERT INTO t VALUES(shell_putsnl(8));ROLLBACK; SELECT * FROM t;",
        "BEGIN; INSERT INTO t VALUES(shell_putsnl(8));COMMIT; SELECT * FROM t;",
        "UPDATE t SET x=shell_putsnl(x+1);SELECT * FROM t;",
        "CREATE TABLE u AS SELECT shell_putsnl(x) v FROM t; SELECT * FROM u;",
        "CREATE VIEW v AS SELECT shell_putsnl(x) a FROM t; SELECT * FROM v;",
        "PRAGMA trusted_schema=ON;CREATE VIEW v AS SELECT shell_putsnl(x) a FROM t; SELECT * FROM v;",
        ".output trace.txt\nSELECT shell_putsnl('x');\n.output stdout\nSELECT 1;",
        ".once trace.txt\nSELECT shell_putsnl(x) FROM t;\nSELECT 2;",
        ".separator '::' '!'\nSELECT shell_putsnl(x),x FROM t;",
        ".nullvalue nil\nSELECT shell_putsnl(NULL);",
        "SELECT shell_putsnl(x) FROM t WHERE shell_putsnl(x)>0;",
        "WITH u(x) AS (VALUES(3),(1),(2)) SELECT shell_putsnl(x) FROM u;",
    ]):
        yield f"query-{i}",(["data.db"],sql)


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
