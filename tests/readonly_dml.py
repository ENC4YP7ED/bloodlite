"""Check read-only DML binding, change counters and recovery across reopen."""
import compare, reopen_check

def cases():
    seed="CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT); INSERT INTO t(x) VALUES('a'),('b');"
    view="SELECT changes(),total_changes(),last_insert_rowid(); SELECT * FROM t ORDER BY k;"
    for mode in ("query", "file"):
        for i,stmt in enumerate((
            "INSERT INTO t(x) VALUES('new')","INSERT OR IGNORE INTO t VALUES(2,'ignore')",
            "UPDATE t SET x='new'","DELETE FROM t", "REPLACE INTO t VALUES(1,'replace')",
            "CREATE TABLE u(x)", "DROP TABLE t", "DELETE FROM t WHERE k=23",
            "INSERT INTO missing VALUES(11)", "UPDATE t SET missing=4", "DELETE FROM missing",
            "WITH a(x) AS (VALUES('hi')) INSERT INTO t(x) SELECT x FROM a",
            "UPDATE t SET x='new' RETURNING k", "DELETE FROM t WHERE x IS NULL RETURNING *",
        )):
            flags=("-readonly",) if mode=="file" else ()
            first=[compare.Step(seed)] if mode=="file" else []
            before="" if mode=="file" else seed+" PRAGMA query_only=ON;\n"
            after="" if mode=="file" else "\nPRAGMA query_only=OFF;\nINSERT INTO t(x) VALUES('ok');\n"+view
            yield f"{mode}-{i}",first+[compare.Step(before+stmt+";\n"+view+after+"\n",flags,stdin=True,expected_exit=1),compare.Step(view)]
if __name__=="__main__":
    raise SystemExit(reopen_check.main("readonly-dml",cases(),"readonly-dml.json"))
