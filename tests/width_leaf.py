"""Reopen a single WITHOUT ROWID leaf under a split or unsplit catalog."""
import compare
import reopen_check


def histories():
    for width in (512, 1024, 4096):
        # The second schema row moves sqlite_schema below an interior page.
        # Neither the user table nor the pad column itself needs overflow.
        pad = "CREATE TABLE p(x DEFAULT '" + "p" * (width - 192) + "');"
        for label, before, key, extra in (
            ("flat", "", "", ""),
            ("split", "", "", pad),
            ("shifted", "PRAGMA auto_vacuum=INCREMENTAL;CREATE TABLE q(x);", "", pad),
            ("secondary", "", " UNIQUE", pad),
        ):
            setup = (f"PRAGMA page_size={width};" + before +
                     f"CREATE TABLE t(a TEXT PRIMARY KEY,b{key}) WITHOUT ROWID;"
                     "INSERT INTO t VALUES('a','x');" + extra)
            check = "SELECT * FROM t ORDER BY a;PRAGMA integrity_check;"
            for name, operation in (
                ("rollback", "BEGIN;INSERT INTO t VALUES('b','y');ROLLBACK;SELECT * FROM t;"),
                ("append", "BEGIN;INSERT INTO t VALUES('b','y');COMMIT;"),
                ("resize", "UPDATE t SET b='longer' WHERE a='a';"),
                ("replace", "UPDATE t SET b='z' WHERE a='a';"),
                ("rekey", "UPDATE t SET a='b' WHERE a='a';"),
            ):
                yield f"{width}-{label}-{name}", [
                    compare.Step(setup), compare.Step(operation), compare.Step(check)
                ]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("width-leaf", histories(), "width-leaf.json"))
