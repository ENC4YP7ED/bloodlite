"""Schema PRAGMA CLI checks against clean databases and reopens."""
import compare
import reopen_check


def cases():
    ordinary = "CREATE TABLE p(id INTEGER PRIMARY KEY,x INT);INSERT INTO p VALUES(1,2);CREATE TABLE c(x REFERENCES p);"
    mixed = ordinary + "CREATE VIEW v AS SELECT * FROM p;CREATE VIEW constant AS SELECT 1;"
    for i,base in enumerate(("", ordinary, mixed)):
        for j,value in enumerate(("=45", "=0", "=-2", "(9)", "=2147483648")):
            sql = base + "\nPRAGMA defer_foreign_keys=ON;\nPRAGMA schema_version" + value + ";\nPRAGMA defer_foreign_keys;\nPRAGMA schema_version;"
            yield f"version-{i}-{j}", [compare.Step(sql+"\n",stdin=True), compare.Step("PRAGMA schema_version;")]
    for i,base in enumerate(("",ordinary, mixed,
        "CREATE TABLE t(x TEXT PRIMARY KEY) WITHOUT ROWID, STRICT; CREATE VIEW v AS SELECT x FROM t;",
        "CREATE VIEW a AS SELECT * FROM nonexistent;CREATE VIEW v AS SELECT 1,2;",
        "CREATE TABLE a(x);CREATE TABLE b(y);CREATE VIEW v(p,q) AS SELECT x,y FROM a,b;",
        "CREATE TABLE a(x);CREATE TABLE b(x);CREATE TABLE c(x);CREATE VIEW v AS SELECT 1;",
        "CREATE TABLE x(k INT);CREATE VIEW v AS SELECT 1 k;CREATE TABLE z(k REAL);",
    )):
        for j,op in enumerate(("PRAGMA table_list", "PRAGMA main.table_list", "PRAGMA table_list('V')",
                               "SELECT * FROM pragma_table_list ORDER BY 1,2")):
            sql = base + "\nPRAGMA defer_foreign_keys=ON;\n" + op + ";\nPRAGMA defer_foreign_keys;\n"
            yield f"list-{i}-{j}", [compare.Step(sql,stdin=True),compare.Step(op+";",('-quote','-header'))]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("schema-pragmas", cases(), "schema-pragmas.json"))
