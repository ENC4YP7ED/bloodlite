"""Reopen after schema changes, including rejected statements."""
import compare

def cases():
    show="SELECT type,name,tbl_name,rootpage,sql FROM sqlite_schema ORDER BY rowid; PRAGMA table_xinfo(t); SELECT * FROM t ORDER BY 1; PRAGMA schema_version;"
    for rows in ('', "INSERT INTO t VALUES(1,'x',9),(2,'y',3);"):
        for suffix in ('',' STRICT'):
            for j,spec in enumerate(['q REAL','q TEXT DEFAULT NULL','q INTEGER NOT NULL','q INTEGER NOT NULL DEFAULT 10','q INTEGER DEFAULT (5)','q INTEGER DEFAULT (2+3)','q TEXT DEFAULT CURRENT_TIMESTAMP','q INTEGER UNIQUE','q INTEGER PRIMARY KEY','a TEXT','q INT DEFAULT 3 CHECK(q>4)','q INTEGER AS (b+4)','q INT AS(b*2) STORED','q INTEGER REFERENCES p(id) DEFAULT 7','q INTEGER CHECK (b<7)','q TEXT DEFAULT \'it\'\'s fine\'','q BLOB DEFAULT X\'FF\'','q INT GENERATED ALWAYS AS (b+1) VIRTUAL NOT NULL','q ANY DEFAULT 1','q VARCHAR(32)']):
                setup="CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE t(id INTEGER PRIMARY KEY, a TEXT, b INT)"+suffix+";"+rows
                yield f"add-{int(bool(rows))}-{int(bool(suffix))}-{j}",[compare.Step(setup),compare.Step("PRAGMA foreign_keys=ON; ALTER TABLE t ADD COLUMN "+spec+";"),compare.Step(show,("-quote",))]
    for j,obj in enumerate(['','CREATE INDEX ix ON t(b);','CREATE INDEX ix ON t(a);','CREATE UNIQUE INDEX ix ON t(a);','CREATE VIEW v AS SELECT a FROM t;','CREATE VIEW v AS SELECT b FROM t;', 'CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT NEW.a; END;', 'CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT NEW.b; END;','CREATE INDEX ix ON t(b) WHERE a IS NOT NULL;','CREATE INDEX ix ON t(lower(a));']):
        for k,change in enumerate(['DROP COLUMN a','DROP COLUMN id','DROP COLUMN absent','RENAME COLUMN a TO label','RENAME COLUMN a TO "pretty name"','RENAME COLUMN a TO b','RENAME COLUMN b TO id','RENAME COLUMN absent TO other']):
            setup="CREATE TABLE t(id INTEGER PRIMARY KEY, a TEXT, b INT); INSERT INTO t VALUES(1,'x',9),(2,'y',3);"+obj
            yield f'alter-{j}-{k}',[compare.Step(setup),compare.Step('ALTER TABLE t '+change+';'),compare.Step(show,("-quote",))]
    for j,ddl in enumerate(['CREATE TABLE t(a TEXT UNIQUE, b INT);','CREATE TABLE t(a INT PRIMARY KEY,b INT) WITHOUT ROWID;','CREATE TABLE t(a TEXT,b INT,UNIQUE(a));','CREATE TABLE t(a INT,b INT,CHECK(a>0));','CREATE TABLE t(a INT,b INT, c INT AS(a+b));','CREATE TABLE t(a INT);']):
        yield f'drop-{j}',[compare.Step(ddl),compare.Step('ALTER TABLE t DROP a;'),compare.Step(show,("-quote",))]

if __name__=='__main__':
    import reopen_check
    raise SystemExit(reopen_check.main('schema',cases(),'alter_compare-results.json'))
