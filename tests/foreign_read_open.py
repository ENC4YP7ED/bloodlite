"""Open oracle differences. The final defer_foreign_keys flag already agrees.

These cases still differ in table/view catalog output, defensive schema_version
handling, function enumeration, and parent INSERT bytecode respectively.
"""
import compare
import reopen_check


def cases():
    base = "PRAGMA foreign_keys=ON;CREATE TABLE p(id INTEGER PRIMARY KEY,x INT);INSERT INTO p VALUES(1,2);CREATE TABLE c(x REFERENCES p);CREATE VIEW v AS SELECT * FROM p;CREATE VIEW constant AS SELECT 1;"
    for op in ("PRAGMA table_list", "PRAGMA schema_version=45", "PRAGMA function_list",
               "EXPLAIN INSERT INTO p VALUES(8,3)"):
        sql = base + "\nPRAGMA defer_foreign_keys=ON;\n" + op + ";\nPRAGMA defer_foreign_keys;\n"
        yield op, [compare.Step(sql, stdin=True),
                   compare.Step("SELECT name FROM sqlite_schema ORDER BY name; PRAGMA foreign_key_check;",
                                ("-quote", "-header"))]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("foreign-read-open", cases(), "foreign-read-open.json"))
