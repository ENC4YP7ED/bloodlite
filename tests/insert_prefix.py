"""Consecutive single-row appends and fallback across physical boundaries."""
import compare
import reopen_check


def cases():
    for width in (512, 1024, 4096, 65536):
        for start in (-3, 119, 16376, 2097150):
            for end in ("COMMIT", "ROLLBACK"):
                seed = f"PRAGMA page_size={width};CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT);"
                def rows(lo, count):
                    sql = []
                    for j in range(count):
                        k = lo+j
                        prefix = ["INSERT INTO t VALUES", "inSert\ninto T\nvalues ", "insert into t values\n", "INSERT INTO t VALUES "][j//37 % 4]
                        sql.append(prefix + f"({k},'λ{j};row');\n")
                    return "".join(sql)
                read = "SELECT k,x FROM t ORDER BY k;PRAGMA integrity_check;"
                meta = "SELECT changes(),total_changes(),last_insert_rowid();"
                write = rows(start, 154)
                # Re-enter the fast path only after the parent has handled the list.
                write += f"INSERT INTO t VALUES({start+154},'p'),({start+155},'q');\n"
                write += rows(start+156, 61)
                yield f"{width}-{start}-{end}", [
                    compare.Step(seed), compare.Step("BEGIN;"+write+meta+end+";"+meta),
                    compare.Step(read), compare.Step(rows(start+217, 46)+meta), compare.Step(read)]
    first = "CREATE TABLE t(k INTEGER PRIMARY KEY,x TEXT);CREATE TABLE t2(k INTEGER PRIMARY KEY,x TEXT);"
    for head in ("INSERT INTO t VALUES", "INSERT\nINTO t\nVALUES\n", "insert into t values  "):
        for middle in ("INSERT INTO t2 VALUES(4,'b');", "insert into t VALUES(2,'x');",
                       "insert into t values(3,);","INSERT INTO t (k,x) VALUES(3,'a');",
                       "INSERT INTO t VALUES(3,'a'),(4,'b');",
                       "INSERT INTO t VALUES(3,'a');DELETE FROM t WHERE k=1;",
                       "SAVEPOINT s;INSERT INTO t VALUES(4,'m');ROLLBACK TO s;RELEASE s;"):
            sql = head+"(1,'first');\n"+head+"(2,'second');\n"+middle+"\n"+head+"(5,'after');\n"+head+"(6,'last');\n"
            yield f"prefix-{head.count(chr(10))}-{len(head)}-{middle}", [
                compare.Step(first),compare.Step(sql),compare.Step("SELECT * FROM t;SELECT * FROM t2;")]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("insert-prefix", cases(), "insert-prefix.json"))
