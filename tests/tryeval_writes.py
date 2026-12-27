"""Nested SQL side effects, transactions, error recovery and file reopening."""
import sys
import compare
import reopen_check


def call(sql):
    return "tryeval('" + sql.replace("'", "''") + "')"


def q(*args):
    return "SELECT " + ",".join(call(sql) for sql in args) + ";"


def statements():
    for sql in ("CREATE TABLE u(x)", "INSERT INTO t(x) VALUES(2)",
                "UPDATE t SET x=5 RETURNING x", "DELETE FROM t", "PRAGMA user_version=9",
                "PRAGMA user_version(9)", "BEGIN"):
        yield q(sql)
    for sql in (
        "CREATE TABLE u(x INTEGER PRIMARY KEY,y TEXT)",
        "CREATE TEMP TABLE u(x)", "CREATE INDEX ux ON t(x)", "CREATE VIEW v AS SELECT x FROM t",
        "ALTER TABLE t ADD COLUMN n", "ALTER TABLE t RENAME COLUMN x TO y",
        "INSERT INTO t VALUES(4,'d')", "INSERT INTO t VALUES(4,'d') RETURNING x,id",
        "INSERT INTO t VALUES(4,'d'),(5,'e') RETURNING id,x",
        "INSERT INTO t(id) VALUES(4) RETURNING x", "INSERT INTO t VALUES(1,'d')",
        "INSERT OR REPLACE INTO t VALUES(1,'d') RETURNING x",
        "INSERT OR IGNORE INTO t VALUES(1,'d') RETURNING id",
        "INSERT INTO t VALUES(4,'d') ON CONFLICT(id) DO NOTHING RETURNING id",
        "INSERT INTO t VALUES(4,?) RETURNING id", "INSERT INTO t(x) VALUES('d') RETURNING id",
        "UPDATE t SET x='d'", "UPDATE t SET x='d' WHERE id=2 RETURNING x",
        "UPDATE t SET x='d' WHERE 0 RETURNING x", "UPDATE t SET x='d' RETURNING id,x",
        "DELETE FROM t WHERE id=2", "DELETE FROM t WHERE id>1 RETURNING x,id", "DELETE FROM t",
        "INSERT INTO u VALUES(1)", "INSERT INTO t VALUES(4,abs(-9223372036854775808))",
        "SELECT abs(-9223372036854775808)", "PRAGMA user_version=7", "PRAGMA user_version(7)",
        "PRAGMA application_id=42", "PRAGMA foreign_keys=ON", "PRAGMA query_only=ON",
        "PRAGMA recursive_triggers=ON", "BEGIN IMMEDIATE", "SAVEPOINT a", "COMMIT", "ROLLBACK",
    ):
        yield "SELECT " + call(sql) + ",changes(),total_changes(),last_insert_rowid();" + q(
              "SELECT count(*) FROM t", "PRAGMA user_version", "PRAGMA foreign_keys", "PRAGMA query_only")
    insert = "INSERT INTO t(x) VALUES('z') RETURNING id"
    update = "UPDATE t SET x='y' WHERE id=1 RETURNING x"
    for sqls in [
        ("BEGIN", insert, "COMMIT"), ("BEGIN", insert, "ROLLBACK"), ("BEGIN", insert),
        ("SAVEPOINT a", insert, "ROLLBACK TO a", "RELEASE a"),
        ("BEGIN", insert, "SAVEPOINT a", update, "ROLLBACK TO a", "RELEASE a", "COMMIT"),
        ("BEGIN", insert, "INSERT OR ROLLBACK INTO t VALUES(1,2)", "COMMIT"),
        ("BEGIN", insert, "INSERT OR FAIL INTO t VALUES(1,2)", "COMMIT"),
        ("BEGIN", insert, "INSERT OR IGNORE INTO t VALUES(1,2)", "COMMIT"),
        ("PRAGMA query_only=ON", insert, "PRAGMA query_only=OFF", insert),
        ("PRAGMA foreign_keys=ON", "CREATE TABLE u(x REFERENCES t(id))", "INSERT INTO u VALUES(8)",
         "SELECT count(*) FROM u"),
        ("CREATE TABLE u(x)", "INSERT INTO u VALUES(2)", "SELECT x FROM u"),
        ("CREATE TEMP TABLE tmp(x)", "INSERT INTO tmp VALUES(2)", "SELECT x FROM tmp"),
        ("CREATE TABLE u(x)", "DROP TABLE u", "SELECT count(*) FROM u"),
        (insert, update, "SELECT x FROM t WHERE id=1", "SELECT count(*) FROM t"),
        ("SELECT " + call(insert), "SELECT count(*) FROM t"),
        ("SELECT 1;DELETE FROM t", "SELECT count(*) FROM t"),
        ("INSERT INTO t(x) VALUES(7);DELETE FROM t", "SELECT count(*) FROM t"),
        ("CREATE TRIGGER tr AFTER INSERT ON t BEGIN UPDATE t SET x='seen' WHERE id=new.id; END",
         insert, "SELECT x FROM t ORDER BY id DESC LIMIT 1"),
        ("BEGIN", "BEGIN", insert, "COMMIT", "ROLLBACK"),
        ("SAVEPOINT a", insert, "RELEASE a"),
    ]:
        yield q(*sqls) + "SELECT changes(),total_changes(),last_insert_rowid();"
    for sql in [
        "BEGIN;" + q(insert) + "ROLLBACK;", "BEGIN;" + q(insert) + "COMMIT;",
        q("BEGIN") + "INSERT INTO t(x) VALUES(1);" + q("COMMIT"),
        q("BEGIN") + "INSERT INTO t(x) VALUES(1);" + q("ROLLBACK"),
        "SAVEPOINT a;" + q(insert, "ROLLBACK TO a") + "RELEASE a;",
        q(insert) + q(update), "SELECT " + call(insert) + ",abs(-9223372036854775808);",
        "SELECT coalesce(7," + call(insert) + ");",
        "SELECT CASE WHEN 0 THEN " + call(insert) + " ELSE 1 END;",
        "SELECT " + call(insert) + " WHERE 0;", "SELECT " + call(insert) + " LIMIT 0;",
        "SELECT " + call(insert) + " WHERE 1;", "VALUES (" + call(insert) + ");",
        "SELECT " + call(insert) + " UNION ALL SELECT " + call(insert) + ";",
        "SELECT " + call(insert) + " FROM (SELECT 1 UNION ALL SELECT 2);",
        "WITH a(x) AS (VALUES(3)) SELECT " + call(insert) + " FROM a;",
        "SELECT " + call(update) + " FROM t WHERE id=1;",
        "SELECT " + call("INSERT INTO t VALUES(4,'d') RETURNING id") + " FROM t WHERE id=1;",
        "BEGIN;" + q("ROLLBACK") + "INSERT INTO t(x) VALUES('d');",
        "BEGIN;" + q("COMMIT") + "INSERT INTO t(x) VALUES('d');",
    ]:
        yield sql


def cases():
    seed = "CREATE TABLE t(id INTEGER PRIMARY KEY,x);INSERT INTO t VALUES(1,'a'),(2,'b'),(3,'c');"
    end = ("PRAGMA integrity_check;PRAGMA user_version;PRAGMA application_id;"
           "SELECT name,type,sql FROM sqlite_schema ORDER BY name;SELECT * FROM t ORDER BY id;")
    for i, sql in enumerate(statements()):
        yield f"effect-{i}", [compare.Step(seed), compare.Step(sql), compare.Step(end)]

    insert = "INSERT INTO t(x) VALUES('text') RETURNING id"
    for i, statement in enumerate([insert, "DELETE FROM t", "UPDATE t SET x=5", "CREATE TABLE u(x)",
                                   "PRAGMA user_version=9", "SELECT count(*) FROM t",
                                   "INSERT INTO t VALUES(4,'d'),(5,'e')", "DROP TABLE t"]):
        yield f"readonly-{i}", [compare.Step(seed), compare.Step(q(statement), ("-readonly",)), compare.Step(end)]
    for i, name in enumerate(['"tryeval"', '[TrYeVaL]', '`tryeval`', 'TRYEVAL']):
        sql = "SELECT " + call(insert).replace("tryeval", name) + " FROM t WHERE id=2;"
        yield f"quoted-{i}", [compare.Step(seed), compare.Step(sql), compare.Step(end)]
    for i, order in enumerate(["v", "1", "v DESC", "v COLLATE binary", "1 DESC", "v,1"]):
        for j, tail in enumerate(["", " LIMIT 2", " LIMIT 1 OFFSET 1"]):
            sql = "SELECT " + call(insert) + " AS v FROM (SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3) ORDER BY " + order + tail + ";"
            yield f"ordered-{i}-{j}", [compare.Step(seed), compare.Step(sql), compare.Step(end)]
    for i, sql in enumerate([
        "WITH a(x) AS (SELECT " + call(insert) + ") SELECT x FROM a;",
        "SELECT " + call(insert) + " WHERE 0;",
        "SELECT " + call(insert) + ", no_such_function(1);",
        "SELECT " + call(insert) + " FROM unknown_source;",
        "SELECT " + call("SELECT " + call(insert)) + ",changes(),total_changes();",
        "SELECT " + call(insert) + ";" + q("PRAGMA query_only=ON", insert, "PRAGMA query_only=OFF", insert),
        "SELECT " + call(insert) + "," + call("SELECT abs(-9223372036854775808)") + ";",
        "BEGIN;" + q(insert) + "SELECT abs(-9223372036854775808);",
    ]):
        yield f"fault-{i}", [compare.Step(seed), compare.Step(sql), compare.Step(end)]

    for i, sql in enumerate([
        "INSERT INTO t(x) VALUES(" + call("SELECT x FROM t WHERE id=2") + ");",
        "INSERT INTO t(x) VALUES(" + call("SELECT count(*) FROM t") + ");",
        "INSERT INTO t(x) VALUES(" + call("SELECT " + call("SELECT x FROM t WHERE id=3")) + ");",
        "INSERT INTO t(x) VALUES(" + call("WITH a(v) AS (SELECT x FROM t WHERE id=1) SELECT v FROM a") + ");",
        "INSERT INTO t(x) VALUES(" + call("SELECT x FROM missing") + ");",
        "UPDATE t SET x=" + call("SELECT x FROM t WHERE id=1") + " WHERE id=2;",
        "DELETE FROM t WHERE id=" + call("SELECT max(id) FROM t") + ";",
        "SELECT " + call("SELECT " + call("SELECT 97")) + ";",
    ]):
        yield f"nested-read-{i}", [compare.Step(seed), compare.Step(sql), compare.Step(end)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("tryeval-writes", cases(), "tryeval-writes.json"))
