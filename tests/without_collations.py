"""Exercise explicit per-term collations in rowidless key definitions."""
import compare
import reopen_check


def cases():
    for clause in ["a COLLATE NOCASE", "a COLLATE nocase DESC", "a COLLATE BINARY,b DESC",
                   "a COLLATE RTRIM,b COLLATE NOCASE", "b DESC,a COLLATE nocase",
                   "b COLLATE RTRIM DESC,a COLLATE NOCASE ASC"]:
        for partial in ["", " COLLATE NOCASE", " COLLATE RTRIM"]:
            ddl = "CREATE TABLE t(a TEXT" + partial + ",b TEXT,n INT,PRIMARY KEY(" + clause + ")) WITHOUT ROWID;"
            insert = "INSERT INTO t VALUES('beta','1',3),('Alpha','2',5),('Zoo','3',7);"
            for j, query in enumerate([
                "PRAGMA index_xinfo(t);SELECT * FROM t;",
                "INSERT OR IGNORE INTO t VALUES('BETA','1',42); SELECT changes();",
                "INSERT OR IGNORE INTO t VALUES('beta ','1',42); SELECT changes();",
                "UPDATE t SET n=n+4 WHERE n<>5;",
                "DELETE FROM t WHERE n=5;",
            ]):
                yield f"{clause}/{partial}/{j}", [
                    compare.Step(ddl + insert), compare.Step(query),
                    compare.Step("PRAGMA integrity_check;SELECT a,b,n FROM t ORDER BY a,b;"),
                ]
    for clause in ["a COLLATE unknown", "a COLLATE UNKNOWN,b DESC"]:
        yield f"error/{clause}", [compare.Step(f"CREATE TABLE t(a TEXT,b TEXT,PRIMARY KEY({clause})) WITHOUT ROWID;")]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("without-collations", cases(), "without-collations.json"))
