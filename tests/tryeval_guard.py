"""An unsupported nested mutation must report an error and preserve the file."""
from pathlib import Path
import subprocess
import sys
import tempfile


def call(sql):
    return "tryeval('" + sql.replace("'", "''") + "')"


def run(binary):
    count = 0
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        path = work / "test.db"

        def execute(sql):
            return subprocess.run([binary, path.name, sql], cwd=work, capture_output=True, timeout=5)

        seed = "CREATE TABLE t(x);CREATE TABLE u(v);INSERT INTO t VALUES(1);"
        execute(seed).check_returncode()
        before = path.read_bytes()
        for inner in ("INSERT INTO t VALUES(8) RETURNING x", "/* comment */ UPDATE t SET x=4",
                      ";DELETE FROM t", "CREATE TABLE tmp(v)", "PRAGMA user_version=9",
                      "BEGIN", "WITH a(x) AS (SELECT 4) INSERT INTO u SELECT x FROM a",
                      "SELECT " + call("INSERT INTO t VALUES(9) RETURNING x")):
            for outer in ("INSERT INTO t VALUES({});", "UPDATE t SET x={};"):
                sql = outer.format(call(inner))
                trial = execute(sql)
                if (trial.returncode != 1 or b"tryeval() requires a read-only query" not in trial.stderr
                        or trial.stdout or path.read_bytes() != before or set(work.iterdir()) != {path}):
                    raise AssertionError((sql, trial.returncode, trial.stdout, trial.stderr[:160]))
                count += 1
        check = execute("PRAGMA integrity_check;SELECT * FROM t;SELECT count(*) FROM u;")
        if (check.returncode or check.stderr or check.stdout != b"ok\n1\n0\n" or path.read_bytes() != before):
            raise AssertionError("Unexpected database after restart")
    print(f"{count} rejected mutations, identical files and clean restart")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
