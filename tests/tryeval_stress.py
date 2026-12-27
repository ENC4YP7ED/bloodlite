"""Repeat nested reads, caught errors and writes in a single shell connection."""
import compare
import reopen_check


def cases():
    seed = 'CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT);INSERT INTO t VALUES(1,\'seed\');'
    read = "SELECT count(*),sum(k),sum(length(x)) FROM t;PRAGMA integrity_check;"
    for kind, body, n in [
        ("compute", "SELECT tryeval('SELECT 9+15');", 8192),
        ("read", "SELECT tryeval('SELECT x FROM t WHERE k=1');", 4096),
        ("error", "SELECT tryeval('SELECT * FROM absent', 'caught');", 2048),
        ("write", "SELECT tryeval('INSERT INTO t(x) VALUES(''test'') RETURNING k');", 512),
        ("savepoint", "SAVEPOINT s;SELECT tryeval('DELETE FROM t RETURNING x');ROLLBACK TO s;RELEASE s;", 128),
    ]:
        yield kind, [compare.Step(seed),compare.Step("BEGIN;\n"+(body+"\n")*n+read+"COMMIT;\n",stdin=True),compare.Step(read)]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("tryeval-stress", cases(), "tryeval-stress.json"))
