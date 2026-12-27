"""Known same-connection limits. Any divergent history exits nonzero."""
import compare
import reopen_check


def call(sql):
    return "tryeval('" + sql.replace("'", "''") + "')"


def cases():
    seed = ("CREATE TABLE t(id INTEGER PRIMARY KEY,x); CREATE TABLE u(v);"
            "INSERT INTO t VALUES(1,'one'),(2,'two');")
    end = "PRAGMA integrity_check;SELECT id,x FROM t ORDER BY id;SELECT v FROM u;"
    write = call("INSERT INTO u VALUES(8) RETURNING v")
    nested = "SELECT 1"
    for _ in range(5):
        nested = "SELECT " + call(nested)
    for name, sql in [
        ("insert-expression", "INSERT INTO t(x) VALUES(" + write + ");"),
        ("update-expression", "UPDATE t SET x=" + write + " WHERE id=2;"),
        ("trusted-trigger", "PRAGMA trusted_schema=ON;CREATE TRIGGER tr AFTER INSERT ON t "
         "BEGIN SELECT " + write + "; END; INSERT INTO t(x) VALUES('new');"),
        ("trusted-view", "PRAGMA trusted_schema=ON;CREATE VIEW v AS SELECT " + write + " AS x;SELECT * FROM v;"),
        ("source-mutated", "SELECT id," + call("UPDATE t SET x='new' WHERE id=2") + ",x FROM t ORDER BY id;"),
        ("depth-five", nested + ";"),
    ]:
        yield name, [compare.Step(seed), compare.Step(sql), compare.Step(end)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("tryeval-limits", cases(), "tryeval-limits.json"))
