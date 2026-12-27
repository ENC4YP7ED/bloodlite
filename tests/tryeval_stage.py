"""Cross-table nested writes and bounded live-read visibility, with restarts."""
import compare
import reopen_check


def call(sql):
    return "tryeval('" + sql.replace("'", "''") + "')"


def cases():
    seed = ("CREATE TABLE t(id INTEGER PRIMARY KEY,x); CREATE TABLE u(v);"
            "INSERT INTO t VALUES(1,'one'),(2,'two'),(3,'three');")
    end = ("PRAGMA integrity_check;SELECT id,x FROM t ORDER BY id;"
           "SELECT rowid,v FROM u ORDER BY rowid;")
    counters = "SELECT changes(),total_changes(),last_insert_rowid();"
    insert = "INSERT INTO u VALUES(8) RETURNING v"
    nested = "SELECT " + call("INSERT INTO u VALUES(9) RETURNING v")
    # These four operations for both outer forms previously had to be
    # refused. Exercise the exact original preconditions as well.
    for i, sql in enumerate([insert, "/* comment */ UPDATE u SET v=4", ";DELETE FROM u", nested]):
        for j, outer in enumerate(["INSERT INTO t VALUES({});", "UPDATE t SET x={};"]):
            yield f"former-guard-{i}-{j}", [
                compare.Step("CREATE TABLE t(x);CREATE TABLE u(v);INSERT INTO t VALUES(1);"),
                compare.Step(outer.format(call(sql))),
                compare.Step("PRAGMA integrity_check;SELECT * FROM t;SELECT * FROM u;")]
    for i, sql in enumerate([
        insert, nested, "INSERT INTO u VALUES(NULL) RETURNING v",
        "INSERT INTO u VALUES(x'00AA') RETURNING v", "INSERT INTO u VALUES('π') RETURNING v",
        "INSERT INTO u VALUES(7.5) RETURNING v", "INSERT INTO u VALUES(1),(2) RETURNING v",
        "INSERT INTO u VALUES(5);DROP TABLE t", "UPDATE u SET v=4 RETURNING v",
        "DELETE FROM u WHERE rowid=1 RETURNING v", "DELETE FROM u RETURNING v",
        "UPDATE u SET v=v+1", "INSERT INTO u(v) SELECT x FROM t WHERE id=2 RETURNING v",
        "INSERT INTO u VALUES(abs(-9223372036854775808)) RETURNING v",
        "INSERT INTO missing VALUES(2)", "INSERT INTO u VALUES(?,2)",
    ]):
        for j, outer in enumerate(["INSERT INTO t(x) VALUES({});", "UPDATE t SET x={} WHERE id=2;",
                                   "UPDATE t SET x={} WHERE id<3;"]):
            yield f"dml-{i}-{j}", [compare.Step(seed + "INSERT INTO u VALUES(2),(3);"),
                                    compare.Step(outer.format(call(sql)) + counters), compare.Step(end)]
    for i, sql in enumerate([
        "INSERT INTO t(x) VALUES(" + call(insert) + ");",
        "UPDATE t SET x=" + call(insert) + " WHERE id=1;",
        "DELETE FROM t WHERE id=" + call("INSERT INTO u VALUES(2) RETURNING v") + ";",
        "INSERT INTO t(x) VALUES(" + call(insert) + "),(" + call(insert) + ");",
        "INSERT INTO t(x) VALUES(" + call(insert) + "+" + call("SELECT count(*) FROM u") + ");",
        "SELECT " + call("INSERT INTO t(x) VALUES(" + call(insert) + ") RETURNING id") + ";",
    ]):
        for j, (begin, close) in enumerate([("", ""), ("BEGIN;", "COMMIT;"), ("BEGIN;", "ROLLBACK;"),
                ("SAVEPOINT s;", "ROLLBACK TO s;RELEASE s;")]):
            yield f"atomic-{i}-{j}", [compare.Step(seed), compare.Step(begin + sql + close + counters),
                                       compare.Step(end)]
    for i, sql in enumerate([insert, "UPDATE u SET v=v+2 RETURNING v", "DELETE FROM u RETURNING v"]):
        for j, (op, action) in enumerate([
            ("INSERT", "INSERT INTO t(x) VALUES(3);"), ("UPDATE", "UPDATE t SET x=5 WHERE id=1;"),
            ("DELETE", "DELETE FROM t WHERE id=2;")]):
            for when in ["BEFORE", "AFTER"]:
                stmt = (f"PRAGMA trusted_schema=ON;CREATE TRIGGER tr {when} {op} ON t BEGIN SELECT "
                        + call(sql) + "; END;" + action + counters)
                yield f"trigger-{i}-{j}-{when}", [compare.Step(seed + "INSERT INTO u VALUES(3);"),
                                                   compare.Step(stmt), compare.Step(end)]
        for j, cmd in enumerate(["SELECT * FROM v;", "SELECT x FROM v;", "SELECT * FROM v WHERE 1;"]):
            view = "CREATE VIEW v AS SELECT " + call(sql) + " AS x;"
            yield f"view-{i}-{j}", [compare.Step(seed + "INSERT INTO u VALUES(3);" + view),
                                    compare.Step("PRAGMA trusted_schema=ON;" + cmd + counters),
                                    compare.Step(end)]
    for i, sql in enumerate(["UPDATE t SET x='new' WHERE id=2", "UPDATE t SET x=42", "DELETE FROM t WHERE id=2"]):
        for j, clause in enumerate(["ORDER BY id", "ORDER BY id DESC", "", "WHERE x='two' ORDER BY id"]):
            stmt = "SELECT id,x," + call(sql) + ",x FROM t " + clause + ";"
            yield f"cursor-{i}-{j}", [compare.Step(seed), compare.Step(stmt), compare.Step(end)]
    for i, body in enumerate(["SELECT x FROM t WHERE id=2", "SELECT x'FF00'", "SELECT json('[1,2]')",
                              "SELECT NULL", "SELECT missing", insert]):
        for n in (3, 5, 6, 8):
            stmt = body
            for _ in range(n):
                stmt = "SELECT " + call(stmt)
            yield f"chain-{i}-{n}", [compare.Step(seed), compare.Step(stmt), compare.Step(end)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("tryeval-stage", cases(), "tryeval-stage.json"))
