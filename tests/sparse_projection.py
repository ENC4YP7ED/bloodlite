"""Reopen a file and compare projection binding, rowid shadowing and fallback."""
import point_series


def cases():
    seed="""CREATE TABLE t(id INTEGER PRIMARY KEY, tag TEXT, v BLOB, n INTEGER);
    INSERT INTO t VALUES (1,'π',X'0061FF',NULL),(7,'seven',X'0182',12),
      (9223372036854775807,'last',X'01',3);"""
    queries=[]
    projections=["id","tag,n","v,id,tag","oid,rowid,_rowid_","Tag,TAG,n,id","n,id,tag",
                 "tag AS label, n AS value","t.tag,t.n","*","n+1","NULL","TRUE","'quoted'",
                 "n,abs(n)","DISTINCT tag","tag COLLATE nocase"]
    for cols in projections:
        for key in ["1","0007","8","9223372036854775807"]:
            queries.append(f"SELECT {cols} FROM t WHERE id={key};")
        queries.append("".join(f"SELECT {cols} FROM t WHERE id={n};" for n in (1,9,7,1)))
    for test in ["id=+7","id=-1","id=0x07","id=7.0","id=7e0","id=000_007",
                 "id=9223372036854775808","1=id","n=12","rowid=7","_rowid_=7",
                 "id==7","id IS 7","id=7 LIMIT 0","id=7 OR id=1"]:
        queries.append(f"SELECT id,tag FROM t WHERE {test};")
    queries.extend(["SELECT bad FROM t WHERE id=1;","SELECT tag, FROM t WHERE id=7;",
        "SELECT id,tag FROM main.t WHERE id=7;","SELECT id,tag FROM t AS q WHERE id=7;",
        "SELECT tag FROM t WHERE id=1;SELECT tag FROM t WHERE n=12;",
        "SELECT tag FROM t WHERE id=1;UPDATE t SET n=8 WHERE id=7;SELECT n FROM t WHERE id=7;"])
    yield "plain",seed,queries
    yield "shadow", """CREATE TABLE t(k INTEGER PRIMARY KEY,rowid INTEGER,oid INTEGER,
        _rowid_ INTEGER, "TRUE" TEXT, "FALSE" TEXT);
        INSERT INTO t VALUES(3,10,99,1,'yes','no'),(8,10,80,2,'ok','bad');""",[
        "SELECT rowid,oid,_rowid_ FROM t WHERE k=3;",
        "SELECT k FROM t WHERE rowid=10;","SELECT k FROM t WHERE oid=80;",
        "SELECT k FROM t WHERE _rowid_=1;","SELECT TRUE,FALSE FROM t WHERE k=8;"]
    yield "other-key", """CREATE TABLE t(k TEXT PRIMARY KEY,tag TEXT);
        INSERT INTO t VALUES('007','zero'),('7','other');""", [
        "SELECT tag FROM t WHERE k=7;","SELECT k,tag FROM t WHERE rowid=1;"]
    yield "without-rowid", """CREATE TABLE t(k INTEGER PRIMARY KEY,tag TEXT) WITHOUT ROWID;
        INSERT INTO t VALUES(1,'one'),(2,'two');""",[
        "SELECT tag,k FROM t WHERE k=1;","SELECT tag FROM t WHERE rowid=2;"]


if __name__=="__main__":
    point_series.cases=cases
    raise SystemExit(point_series.main())
