"""First-value shell SQL, with separate reproducible limitations."""
import sys
import compare
import reopen_check


def quoted(sql):
    return "'" + sql.replace("'", "''") + "'"


def cases():
    seed = ("CREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT,y INTEGER);"
            "INSERT INTO t VALUES(1,'one',5),(2,NULL,-7),(3,'three',2);")
    end = "PRAGMA integrity_check;SELECT id,x,y FROM t ORDER BY id;"
    inputs = ["", " ", ";", "; ; SELECT 4;", "-- hello", "-- hello\nselect 4",
              "selec", "select", "select bad", "select bad()", "select * from missing",
              "select 3 where 0", "select null,1", "select 3,4", "values (1),(2)",
              "select 1 union all select 2", "select 1; select 4", "select 3; broken",
              "select 3; delete from t", "select 1/0", "select abs(-9223372036854775808)",
              "select null", "select -9223372036854775808", "select 9223372036854775807",
              "select -1.25", "select 'π🩸'", "select char(0)||'z'", "select x'00FFAA'",
              "select zeroblob(4)", "select ?", "select :abc", "select ?2", "select json('[1]')",
              "select json('bad')", "select max(y) from t", "select count(*) from t",
              "select x from t where id=1", "select x from t where id=2",
              "select x from t order by y desc", "select * from t where 0",
              "select name from sqlite_schema where type='table'", "pragma page_size",
              "pragma user_version", "pragma table_info(t)", "pragma query_only",
              "select changes()", "select total_changes()", "select last_insert_rowid()",
              "with a(x) as (values(9)) select x from a", "select tryeval('select 4')",
              "select tryeval('select x from t where id=1')", "select ?1+?2"]
    for i, sql in enumerate(inputs):
        f = "tryeval(" + quoted(sql) + ")"
        query = f"SELECT typeof({f}),quote({f}),hex({f}),subtype({f});"
        yield f"sql-{i}", [compare.Step(seed), compare.Step(query), compare.Step(end)]
    more = [
        "SELECT tryeval(),tryeval(NULL),tryeval(4),tryeval(1.25),tryeval('1+1');",
        "SELECT tryeval(x'73656c6563742031'),tryeval('select 7'||char(0)||'union all select 2');",
        "SELECT tryeval('select 4',NULL),tryeval('select 5',1,'x'),tryeval('bad',1);",
        "SELECT tryeval('select ?1',2,3),tryeval('select :abc','abc',3),tryeval('select coalesce(?,123)',54);",
        "SELECT tryeval('select 4',abs(-9223372036854775808));",
        "SELECT tryeval('select x from t where id='||id) FROM t ORDER BY id;",
        "SELECT tryeval(NULL),tryeval('select 3,4',1),tryeval('select 3,4',2);",
        "SELECT name,narg,flags FROM pragma_function_list WHERE name='tryeval';",
        "BEGIN;UPDATE t SET y=1; SELECT tryeval('select sum(y) from t');ROLLBACK;",
        "INSERT INTO t VALUES(4,'four',1);SELECT tryeval('select changes()'),tryeval('select last_insert_rowid()');",
        "CREATE TABLE g(a,b GENERATED ALWAYS AS(tryeval('select 4')));",
        "PRAGMA trusted_schema=ON;CREATE TABLE g(a,b GENERATED ALWAYS AS(tryeval('select 4')));",
        "CREATE TABLE g(k CHECK(tryeval('select 4')));",
        "CREATE TABLE g(k DEFAULT(tryeval('select 4')));INSERT INTO g DEFAULT VALUES;",
        "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT tryeval('select 4'); END; INSERT INTO t VALUES(4,'four',1);",
        "CREATE INDEX expr ON t(tryeval('select 4'));",
        "CREATE INDEX expr ON t(x) WHERE tryeval('select 4');",
        "CREATE VIEW v AS SELECT tryeval('select 3') AS x;SELECT * FROM v;",
        "PRAGMA trusted_schema=ON;CREATE VIEW v AS SELECT tryeval('select 3') AS x;SELECT * FROM v;",
    ]
    for i, query in enumerate(more):
        yield f"context-{i}", [compare.Step(seed), compare.Step(query), compare.Step(end)]


def gaps():
    for i, sql in enumerate(["CREATE TABLE u(x)", "INSERT INTO t VALUES(2)",
                             "UPDATE t SET x=5 RETURNING x", "DELETE FROM t", "PRAGMA user_version=9",
                             "PRAGMA user_version(9)", "BEGIN"]):
        yield f"side-effect-{i}", [
            compare.Step("CREATE TABLE t(x);INSERT INTO t VALUES(1);"),
            compare.Step("SELECT tryeval(" + quoted(sql) + ");"),
            compare.Step("PRAGMA user_version;SELECT x FROM t;PRAGMA integrity_check;")]


if __name__ == "__main__":
    if "--gaps" in sys.argv:
        sys.argv.remove("--gaps")
        raise SystemExit(reopen_check.main("tryeval-gaps", gaps(), "tryeval-gaps.json"))
    raise SystemExit(reopen_check.main("tryeval", cases(), "tryeval.json"))
