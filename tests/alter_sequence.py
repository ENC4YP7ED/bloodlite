import compare, reopen_check

def histories():
    for pk,schema in (("rowid","k INTEGER PRIMARY KEY,name TEXT,n INT,active INT,body TEXT)"), ("pk","k INT PRIMARY KEY,name TEXT,n INT,active INT,body TEXT) WITHOUT ROWID"),("compound","k INT,name TEXT,n INT,active INT,body TEXT,PRIMARY KEY(name DESC,k)) WITHOUT ROWID")):
        for index,ddl in (("plain",""),("full","CREATE INDEX q ON t(n DESC,name);"),("part","CREATE INDEX q ON t(n DESC,name) WHERE active=1;")):
            for branch,tail in (("leaf",""),("branch","CREATE TABLE pad(s TEXT DEFAULT '"+"p"*876+"');")):
                rows=','.join(f"({k},'t{k%5}',{k%7},{k%2},'abc{k}')" for k in range(1,12))
                setup='PRAGMA page_size=1024;CREATE TABLE t('+schema+';INSERT INTO t VALUES '+rows+';'+ddl+tail
                alter="ALTER TABLE t ADD COLUMN extra TEXT DEFAULT 'zzz';"
                leave="SELECT * FROM t ORDER BY k;PRAGMA integrity_check;"
                for tag,initial,action,after in (
                    ("add","",alter,"UPDATE t SET body='longer' WHERE k=7;"),
                    ("multi","",alter+"ALTER TABLE t ADD COLUMN aux int DEFAULT 7;","UPDATE t SET n=n+4 WHERE k=7;"),
                    ("new","",alter,"INSERT INTO t(k,name,n,active,body) VALUES(20,'t',6,1,'z');"),
                    ("index","",alter,"CREATE INDEX after_extra ON t(extra);"),
                    ("drop","","ALTER TABLE t DROP COLUMN body;","UPDATE t SET n=n+4 WHERE k=7;"),
                    ("rename","","ALTER TABLE t RENAME COLUMN n TO score;","DELETE FROM t WHERE score<2;"),
                    ("preadd","DELETE FROM t WHERE k=5;",alter,"UPDATE t SET body='longer' WHERE k=7;"),
                    ("predrop","UPDATE t SET body='long lifecycle' WHERE k=3;","ALTER TABLE t DROP COLUMN body;","INSERT INTO t VALUES(20,'t',6,1);"),
                    ("prerename","UPDATE t SET n=n+4 WHERE k=7;","ALTER TABLE t RENAME COLUMN name TO label;","DELETE FROM t WHERE k=2;"),
                    ("tx","DELETE FROM t WHERE k=10;","BEGIN;"+alter+"UPDATE t SET body='long payload' WHERE k=7;ROLLBACK;","UPDATE t SET body='qq' WHERE k=7;"),
                ):
                    steps=[setup]+([initial] if initial else [])+[action,after,leave]
                    yield f"{pk}-{index}-{branch}-{tag}",[compare.Step(q) for q in steps]

if __name__=="__main__":
    raise SystemExit(reopen_check.main("operations",histories(),"operations.json"))

