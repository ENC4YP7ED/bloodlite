#!/usr/bin/env python3
"""Stress-test SELECT output, diagnostic bytes and status using two standalone CLIs."""
import argparse
import subprocess
from pathlib import Path

SETUP = ("CREATE TABLE a(k TEXT,v INTEGER);"
         "INSERT INTO a VALUES ('b',1),('a',2),('b',3),('A',4),(NULL,NULL),('c',1);"
         "CREATE TABLE b(k TEXT,z TEXT);"
         "INSERT INTO b VALUES('a','C'),('b','M'),('b','N'),('d','X');")
CASES = (
    "SELECT '1' IN (SELECT v FROM a)",
    "SELECT 1 IN (SELECT k FROM a)",
    "SELECT v FROM a WHERE v IN (SELECT CAST(v AS TEXT) FROM a)",
    "SELECT (SELECT v FROM a LIMIT 1)='1'",
    "SELECT CAST(1 AS INT)=(SELECT '1')",
    "SELECT 1 IN (SELECT '1')",
    "SELECT k FROM a WHERE k NOT IN (SELECT k FROM b WHERE k IS NULL)",
    "SELECT k, v, count(*) OVER () FROM a HAVING count(*)>1",
    "SELECT 1 IN (SELECT * FROM (VALUES(1),(2)))",
    "SELECT (SELECT x'FF')",
    "SELECT sum(value) FROM generate_series(1,10) LIMIT 1",
    "SELECT count(*) FROM generate_series(1,10) LIMIT 1 OFFSET 1",
    "SELECT DISTINCT value%2 FROM generate_series(1,10) LIMIT 2",
    "SELECT value FROM generate_series(1,10) WHERE value%2=0 ORDER BY value DESC LIMIT 2",
    "SELECT value FROM generate_series(1,10) WHERE value>=3 AND value%2=1 LIMIT 3",
    "SELECT value FROM generate_series(1,10) WHERE value>=9 OR value<3",
    "SELECT value FROM generate_series(1,10) WHERE value>3.1 LIMIT 3",
    "SELECT count(*) FROM generate_series(1,10) WHERE value<3",
    "SELECT sum(value),count(*) FROM generate_series(1,1000,3)",
    "SELECT count(*) FROM generate_series(10,1,-1)",
    "SELECT * FROM generate_series(-7,7,3) WHERE value>=-3 and value<7",
    "SELECT * FROM generate_series(7,-7,-3) WHERE value>=-3 and value<7",
    "SELECT * FROM generate_series(5,-5,-2) ORDER BY 1",
    "SELECT * FROM generate_series(2,7,2) ORDER BY 1 DESC",
    "SELECT * FROM generate_series(1,7,2) LIMIT 2 OFFSET 1",
    "SELECT * FROM generate_series(10) ORDER BY value DESC LIMIT 3",
    "SELECT v FROM a WHERE k IN (SELECT k COLLATE NOCASE FROM b)",
    "SELECT (SELECT 1 WHERE 0) IS NULL",
    "SELECT k,v,ROW_NUMBER() OVER (ORDER BY v) AS rn FROM a WHERE v IS NOT NULL ORDER BY rn",
    "SELECT k,v,COUNT(*) OVER (ORDER BY v) AS r FROM a",
    "SELECT k,v,ROW_NUMBER() OVER (ORDER BY v ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) FROM a",
    "SELECT k,v,SUM(v) OVER (ORDER BY v ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) FROM a",
    "SELECT k,v,LAG(v) OVER (ORDER BY v) FROM a",
    "SELECT k,v,MIN(v) OVER (ORDER BY v ROWS BETWEEN 1 PRECEDING AND 2 FOLLOWING) FROM a",
    "SELECT k,v,AVG(v) OVER (ORDER BY v RANGE BETWEEN 0.5 PRECEDING AND 0.5 FOLLOWING) FROM a",
    "SELECT k,v,SUM(v) OVER (ORDER BY v ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) FROM a",
    "SELECT k,v,FIRST_VALUE(v) OVER (ORDER BY v ROWS BETWEEN 1 FOLLOWING AND 2 FOLLOWING) FROM a",
    "SELECT v,NTILE(0) OVER (ORDER BY v) FROM a",
    "SELECT v,NTH_VALUE(k,0) OVER (ORDER BY v) FROM a",
    "SELECT sum(DISTINCT v) OVER () FROM a",
    "SELECT row_number() OVER missing FROM a",
    "SELECT k, count(*) n FROM a GROUP BY k HAVING n>=1 ORDER BY n DESC,k COLLATE NOCASE",
    "SELECT k,v,(SELECT sum(b.k) FROM b WHERE b.k=a.k) FROM a",
    "SELECT DISTINCT v FROM a ORDER BY v",
    "SELECT count(*) FROM a WHERE v > (SELECT avg(v) FROM a)",
    "SELECT v, (SELECT count(*) FROM a b WHERE b.v<a.v) FROM a",
    "SELECT a.k AS x FROM a WHERE EXISTS (SELECT 1 FROM b AS u WHERE a.k=u.k)",
    "SELECT count(*) FROM a AS t WHERE EXISTS (SELECT 1 FROM a AS u WHERE u.v=t.v AND u.k=t.k)",
    "SELECT a.k, (SELECT z FROM b WHERE a.k=b.k ORDER BY z LIMIT 1) FROM a",
    "SELECT * FROM a NATURAL LEFT JOIN b",
    "SELECT * FROM a RIGHT JOIN b USING(k)",
    "SELECT * FROM a FULL OUTER JOIN b USING(k)",
    "CREATE INDEX ik ON a(k);SELECT * FROM a JOIN b USING(k)",
    "CREATE INDEX ik ON a(k);SELECT a.k FROM a JOIN b ON a.k=b.k",
    "CREATE INDEX ik ON a(k);SELECT * FROM a LEFT JOIN b USING(k)",
    "CREATE INDEX iz ON b(k);SELECT * FROM a JOIN b USING(k)",
    "CREATE INDEX iv ON a(v);SELECT v FROM a GROUP BY v",
    "CREATE INDEX iv ON a(v DESC);SELECT v FROM a ORDER BY v",
    "CREATE INDEX iv ON a(k,v);SELECT * FROM a WHERE k='a'",
    "CREATE INDEX iv ON a(k,v);SELECT * FROM a WHERE k='b' ORDER BY v DESC",
    "CREATE INDEX iv ON a(v DESC);SELECT min(v), k FROM a",
    "CREATE INDEX iv ON a(v DESC);SELECT max(v), k FROM a",
    "CREATE INDEX iv ON a(v);SELECT min(v), k FROM a",
    "CREATE INDEX iv ON a(v);SELECT max(v), k FROM a",
    "CREATE INDEX iv ON a(v);SELECT count(v),sum(v),group_concat(v) FROM a",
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
