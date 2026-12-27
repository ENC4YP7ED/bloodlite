#!/usr/bin/env python3
"""Exercise the pinned shell's typed aggregate and read-only query hashes."""
import compare
import reopen_check


def quoted(sql):
    return compare.Step(sql, ('-quote', '-header'))


def sqltext(text):
    return "'" + text.replace("'", "''") + "'"


def scalar(sql):
    val = sqltext(sql)
    return quoted("SELECT sha1_query(" + val + "),sha3_query(" + val + ");")


def cases():
    sources = ["NULL", "''", "'abc'", "'🐝Ω'", "x''", "x'00FF17'", "x'FEFF0000F8'",
               "CAST(x'FEFF0000F8' AS TEXT)", "char(0)", "'A'||char(0)||'B'",
               "123", "-9345", "1.25", "0.0", "-0.0", "1.23456789012345", "1e90",
               "-9223372036854775808", "9223372036854775807", "1e999",
               "zeroblob(8193)", "printf('%04000d',11)"]
    for i, x in enumerate(sources):
        yield f'aggregate-{i}', [quoted("SELECT " + ",".join("sha3_agg(" + x + size + ")" for size in
            ("", ",224", ",256", ",384", ",512")) + ";")]
        yield f'nested-{i}', [scalar("SELECT " + x + ";")]
    for i, x in enumerate(["NULL", "0", "512", "-1", "223", "225", "384.9", "224.1", "'384B'", "x'323234'", "4294967520", "1e4"]):
        yield f'agg-size-{i}', [quoted("SELECT sha3_agg('abc'," + x + ");")]
        yield f'query-size-{i}', [quoted("SELECT sha3_query('SELECT 1'," + x + ");")]
    for i, q in enumerate(["", "--foo", " ;", "select 1", "select 1;", "select 1;   ", "select 1   ", "  select null;",
                           "select 1; select null", "select 1,2,3", "select null where 0", "SELECT ?", "SELECT ?3,?1",
                           "select '1;2';select 3;", "select 4; select x from missing", "BAD", "select 1; BAD;",
                           "select 1; select missing; select 4;", "create table no_writes(id);", "select 1;create table a(b);select 2;",
                           "select abs(-9223372036854775808);", "select 1 union all select 2;",
                           "with p(a) as (values(44),(55)) select * from p;", "select 1;\n -- q\n select 2;  ",
                           "/*header*/ SELECT 1;", "select sha3_query('select 1')", "values(1),(2),(3)",
                           "SELECT 12.5 AS real,1 AS id, 'abc' as s, x'ff00' AS b, NULL AS n;"]):
        yield f'sql-{i}', [scalar(q)]
    for op,n in (("sha1_query",1),("sha3_query",2),("sha3_agg",2)):
        for count in (0, n+1):
            yield f'arity-{op}-{count}', [quoted(f"SELECT {op}(" + ",".join(["1"]*count) + ");")]
    yield "catalog", [quoted("SELECT * FROM pragma_function_list WHERE name LIKE 'sha%';")]
    yield "window", [quoted("SELECT sha3_agg(3) OVER ();")]
    yield "no-rows", [quoted("SELECT sha3_agg(3) WHERE 0;")]
    yield "nulls", [quoted("SELECT sha1_query(NULL),sha3_query(NULL),sha3_agg(NULL);")]
    yield "changing-size", [quoted("WITH t(a,b) AS (VALUES('a',224),('b',384)) SELECT sha3_agg(a,b) FROM t;")]
    setup = quoted("CREATE TABLE t(id INTEGER PRIMARY KEY,x); INSERT INTO t VALUES(1,1),(2,'a'),(3,NULL),(4,x'80'),(5,1.5),(6,1);")
    for i, expr in enumerate(("sha3_agg(x)", "sha3_agg(x ORDER BY id DESC)", "sha3_agg(DISTINCT x)", "sha3_agg(x) FILTER (WHERE id>3)",
                              "sha3_agg(x) FILTER (WHERE 0)", "sha3_agg(id,384)", "sha3_agg(x,512 ORDER BY id)",
                              "sha3_agg(sha3(x))", "sha3_agg(x||'ok')")):
        yield f'column-{i}',[setup, quoted("SELECT "+expr+" FROM t;"), quoted("SELECT id%2,"+expr+" FROM t GROUP BY id%2;")]
    yield "stored", [setup,quoted("CREATE TABLE h(v BLOB,u TEXT); INSERT INTO h SELECT sha3_agg(x),sha1_query('SELECT * FROM t') FROM t;"),
                     quoted("SELECT * FROM h; PRAGMA integrity_check;"),quoted("UPDATE h SET v=sha3_query('SELECT x FROM t ORDER BY id DESC');"),quoted("SELECT * FROM h;")]
    yield "transaction", [setup,quoted("BEGIN; INSERT INTO t VALUES(7,NULL); SELECT sha1_query('select x from t'); ROLLBACK;"),scalar("select x from t")]
    for i, q in enumerate(("SELECT * FROM t", "SELECT x FROM t WHERE id=2", "SELECT sum(id),count(*) FROM t",
                            "SELECT x FROM t ORDER BY x", "DELETE FROM t", "UPDATE t SET x=9", "DROP TABLE t", "INSERT INTO t VALUES(8,3)")):
        yield f'query-{i}',[setup,scalar(q),quoted("SELECT * FROM t; PRAGMA integrity_check;")]
    for op in ("sha1_query", "sha3_query"):
        yield 'view-'+op,[quoted(f"CREATE VIEW v AS SELECT {op}('SELECT 1') AS x;"),quoted("SELECT * FROM v;")]
    for op in ("sha1_query", "sha3_query"):
        yield 'recursion-'+op, [quoted(f"SELECT {op}('select {op}(''select 2'')');")]
        yield 'readonly-'+op, [setup,quoted(f"SELECT {op}('delete from t');"),quoted("SELECT * FROM t;")]
        yield 'insert-'+op, [setup,quoted("CREATE TABLE d(x);"),quoted(f"INSERT INTO d VALUES ({op}('SELECT id FROM t'));"),quoted("SELECT * FROM d;")]
    yield "runtime-error", [quoted("SELECT sha3_query('SELECT abs(-9223372036854775808)');")]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('query-digests',cases(),'query-digests.json'))
