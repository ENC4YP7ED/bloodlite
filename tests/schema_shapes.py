"""First-table creation, schema reflection, binding, rollback and raw native images."""
import exec_compare


def histories():
    for spelling in ("CREATE TABLE", "CrEaTe  tAbLe", "create\ttable"):
        for t in ("a", "sample_57", "τ", "data$", "t"+"b"*85):
            for i,typ in enumerate(("INTEGER", "text", "BLOB", "numeric", "real", "INT", "", "INTEGER NOT NULL")):
                c="value" if not typ else "value "+typ
                definition=("id integer PRIMARY key, "+c+", label TEXT" if i%2 else
                            "id INTEGER primary KEY not NULL,"+c+",label TEXT NOT NULL")
                tail=(")",");",")  ;")[i%3]
                ddl=spelling+" "+t+" ("+definition+tail
                yield f"{spelling}-{t}-{i}",[
                    "x"+ddl, "@","pSELECT name,sql,rootpage FROM sqlite_schema","s","s","f",
                    "pPRAGMA table_info("+t+")","s","s","s","s","f",
                    "xBEGIN","xINSERT INTO "+t+" VALUES (7,'009','k')","@", "xROLLBACK","@",
                    "xINSERT INTO "+t+" VALUES(NULL,14,'hello')","@",
                    "pSELECT rowid,*,typeof(value) FROM "+t,"s","s","f"]
    for n in (1,2,3,4,5,8,16,24,63,64,65,123):
        cols=["x"+str(i)+" integer" for i in range(n)]
        cols[n//2]+=" PRIMARY KEY"
        yield f"width-{n}",["xCREATE TABLE measurements("+",".join(cols)+")","@",
            "xINSERT INTO measurements VALUES("+",".join(str(i+1) for i in range(n))+")","@",
            "pSELECT * FROM measurements","s","s","f"]
    for i,definition in enumerate(("v integer default 3","v integer primary key autoincrement","a, A",
            "a integer primary key, b INTEGER primary key","k INTEGER PRIMARY key DESC, txt TEXT",
            "v BLOB, foo NUMERIC NOT NULL, check(foo>0)","v INTEGER unique", "k,", "a REAL COLLATE NOCASE",
            "k INTEGER, v TEXT as (k||'a')", "a BLOB(8)", "a INT, b VARCHAR(45)")):
        yield f"fallthrough-{i}",["xCREATE TABLE t("+definition+")",
              "xCREATE TABLE q(x)","@","pSELECT name,sql FROM sqlite_schema ORDER BY rowid","s","s","s","s","f"]
    for i,ddl in enumerate(("CREATE TABLE t(k INT) STRICT", "CREATE TABLE t(k INT PRIMARY KEY) WITHOUT ROWID",
            "CREATE TABLE t(a);CREATE TABLE q(b)", "CREATE TABLE t /* hello */ (x)",
            "create table t(k not null)", "create table if not exists t(k)", "CREATE TABLE main.t(a)")):
        yield f"tail-{i}", ["x"+ddl,"@","pSELECT name,sql,rootpage FROM sqlite_schema ORDER BY rowid","s","s","s","f"]
if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
