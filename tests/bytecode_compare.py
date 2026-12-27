#!/usr/bin/env python3
"""Compare raw EXPLAIN opcode listings, diagnostic bytes and status using two standalone CLIs."""
import argparse
import subprocess
from pathlib import Path

SETUP = ("CREATE TABLE t(id INTEGER PRIMARY KEY, label TEXT, v REAL, a INTEGER, b);"
         "EXPLAIN ")
CASES = (
    "SELECT 1",
    "SELECT NULL,1, -3, 0,1.5, 3.14159, -2.5, 'abc', TRUE, FALSE",
    "SELECT 2147483648, -2147483648, -2147483649, 9223372036854775807",
    "SELECT 1+2",
    "SELECT 1+2,1+2,1-2,2*1",
    "SELECT 1+1, 1, 1+1",
    "SELECT 1+2*3,(1+2)*3",
    "SELECT 1+2*3,(1+2)*3,1+2*3",
    "SELECT 'a'||'b'",
    "SELECT 2=3",
    "SELECT 2<3,4>=5",
    "SELECT NULL IS NULL, 1 IS NULL, NULL IS NOT NULL",
    "SELECT NOT 1,~3",
    "SELECT abs(-3)",
    "SELECT upper('a'),lower('B'),length('abc')",
    "SELECT sqlite_version()",
    "SELECT changes(),last_insert_rowid()",
    "SELECT coalesce(NULL,1)",
    "SELECT CAST(1 AS TEXT),CAST('3' AS INTEGER)",
    "SELECT 1 LIMIT 1",
    "SELECT 1 WHERE 1",
    "SELECT 1 WHERE 0",
    "SELECT 1 WHERE 1=2",
    "SELECT 1 WHERE 1<2",
    "SELECT 2 AND 3, 2 OR 1",
    "SELECT 2+3 AS sum, 'hi' AS s",
    "SELECT * FROM t",
    "SELECT id FROM t",
    "SELECT rowid, label FROM t",
    "SELECT a, id FROM t",
    "SELECT 1 FROM t",
    "SELECT id,label FROM t WHERE a > 1",
    "SELECT id,label FROM t WHERE label='ab'",
    "SELECT id,label FROM t WHERE v <= 3.5",
    "SELECT id,label FROM t WHERE b<>1",
    "SELECT a FROM t WHERE a IS NULL",
    "SELECT a FROM t WHERE a IS NOT NULL",
    "SELECT * FROM t WHERE id=2",
    "SELECT label FROM t WHERE id>3",
    "SELECT id FROM t WHERE id<3",
    "SELECT id FROM t WHERE id>=3 AND id<8",
    "SELECT id FROM t ORDER BY id DESC",
    "SELECT * FROM t LIMIT 2",
    "SELECT id FROM t LIMIT 2 OFFSET 3",
    "SELECT id FROM t LIMIT 0",
    "SELECT a+2 FROM t",
    "SELECT a+2,a-2, a*3 FROM t",
    "SELECT a=2 FROM t",
    "SELECT a+2 FROM t WHERE a>1",
    "SELECT a FROM t WHERE a>3 AND b=4",
    "SELECT label FROM t WHERE label LIKE 'A%'",
    "SELECT upper(label), length(label) FROM t",
    "SELECT a,v FROM t WHERE a<5 LIMIT 3",
    "SELECT count(*) FROM t",
    "SELECT a FROM t WHERE 0",
    "SELECT a FROM t WHERE 1=2",
    "SELECT a+v FROM t",
    "SELECT * FROM t ORDER BY rowid",
    "SELECT * FROM t WHERE id >= 2 ORDER BY id DESC LIMIT 5",
    "SELECT id,label FROM t ORDER BY rowid LIMIT 3",
    "SELECT id FROM t WHERE id=2 AND a=3",
    "SELECT label FROM t WHERE id=2 LIMIT 1",
    "SELECT id,label FROM t WHERE id BETWEEN 1 AND 3",
    "SELECT id FROM t WHERE a=b",
    "SELECT id FROM t WHERE a=label",
    "SELECT label FROM t WHERE 3<a",
    "SELECT label FROM t WHERE label COLLATE NOCASE='abc'",
    "SELECT id,label FROM t WHERE a",
    "SELECT id,label FROM t WHERE a IS 1",
    "SELECT length(label),typeof(a),typeof(label) FROM t",
    "SELECT lower(label),upper(label),substr(label,1,2) FROM t",
    "SELECT substr('abcdef',2,3),round(1.5),printf('%d',2)",
    "SELECT abs(1+2),abs(1+2)",
    "SELECT abs(-3)+2,upper('x')||'a'",
    "SELECT lower(upper('abc'))",
    "SELECT 1.0+1, 1+1.00",
    "SELECT 1, 2+3, -19, 1.0+1.0",
    "SELECT 1+2+3",
    "SELECT CAST('2' AS NUMERIC), CAST(2 AS REAL),CAST('a' AS BLOB)",
    "SELECT label IS NULL, label IS NOT NULL FROM t",
    "SELECT 1 IS 2, 1 IS NOT 2",
    "SELECT -a,+a,~a FROM t",
    "SELECT a*2+1 FROM t",
    "SELECT upper('x') FROM t",
    "SELECT 1 WHERE NULL",
    "SELECT 1 LIMIT -1",
    "SELECT 1 LIMIT 2 OFFSET 3",
    "SELECT count(*) FROM t WHERE a>2",
    "SELECT sum(a) FROM t",
    "SELECT count(a) FROM t",
    "SELECT id,a FROM t WHERE a BETWEEN 1 AND 4",
    "SELECT 'é漢'",
    "SELECT x'4142'",
    "SELECT 5%2,5/2,4 << 1,4 >> 1",
    "SELECT * FROM t ORDER BY id ASC LIMIT 2 OFFSET 3",
    "SELECT * FROM t WHERE id=1",
    "SELECT * FROM t WHERE id>=1",
    "SELECT * FROM t WHERE id BETWEEN 1 AND 20 ORDER BY id DESC",
    "SELECT 1 AND 0,1 OR 0,1 AND 1,1 OR 1,0 OR 0",
    "SELECT 2 AND 3",
    "SELECT 3 OR 2",
    "SELECT sum(a),count(a),avg(a) FROM t",
    "SELECT count(*),sum(a) FROM t",
    "SELECT SUM(v) FROM t WHERE a>1",
    "SELECT avg(a) FROM t",
    "SELECT min(a) FROM t",
    "SELECT count(*) FROM t WHERE label='xyz'",
    "SELECT 1+1",
    "SELECT 1.0+1.00",
    "SELECT CAST('x' AS TEXT)",
    "SELECT 1 ORDER BY 1",
    "SELECT COUNT(*) FROM t WHERE 0",
    "SELECT upper(label),v+1 FROM t WHERE a>=2 LIMIT 2",
    "SELECT id,a,v,label FROM t WHERE id >= 3 AND id <= 4",
    "SELECT NULL, -2, 1.5, 'hi', TRUE, x'4142'",
    "SELECT a+3 FROM t WHERE b>4",
)


def result(binary, statement):
    run = subprocess.run([str(binary.resolve()), '-header', '-quote', ':memory:', SETUP + statement + ';'],
                         capture_output=True, timeout=15)
    return run.returncode, run.stdout, run.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3', type=Path)
    parser.add_argument('bloodlite', type=Path)
    args = parser.parse_args()
    failures = 0
    for sql in CASES:
        expected = result(args.sqlite3, sql)
        actual = result(args.bloodlite, sql)
        if expected != actual:
            print(f'FAIL {sql}\nSQLite    {expected!r}\nBloodLite {actual!r}')
            failures += 1
    print(f'{len(CASES) - failures} passed, {failures} failed')
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
