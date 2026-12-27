#!/usr/bin/env python3
"""Compare ALTER operations, diagnostics and raw closed images at each restart."""
import argparse, tempfile, subprocess, json
from pathlib import Path


def cases():
    schema = "CREATE TABLE t(id INTEGER PRIMARY KEY,a INT,b TEXT);"
    rows = "INSERT INTO t VALUES(1,2,'Abc'),(2,7,'xy');"
    info = "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY rowid; PRAGMA schema_version; PRAGMA integrity_check;"
    view = info+" PRAGMA table_xinfo(t); SELECT * FROM t ORDER BY 1;"
    def alter(name,setup,change,read=view):
        return name,[setup,"ALTER TABLE t "+change+";",read]
    for filled in (False,True):
        yield "virtual-loop-"+str(filled),[
            schema+(rows if filled else ""),
            "ALTER TABLE t ADD COLUMN g INT AS(g+1);",
            "SELECT id,a,b FROM t ORDER BY id; SELECT count(*) FROM t;",
            "SELECT * FROM t;",
            "SELECT g FROM t;",
            "SELECT a FROM t WHERE g=0;",
            "PRAGMA quick_check;",
            "ALTER TABLE t DROP COLUMN g;",
            view]
    for i,typ in enumerate(['"mark"','"order"','"deux mots"','[new]',"名",'alpha','"q""x"','ä','"a"',"'in'",'`text`']):
        yield alter("new-name-"+str(i),schema+rows,"RENAME COLUMN a TO "+typ)
    for i,old in enumerate(['"a"','[a]','`a`',"'a'"]):
        yield alter("old-name-"+str(i),schema.replace("a INT",old+" INT")+rows,"RENAME COLUMN a TO alpha")
    for mode in ("VIRTUAL","STORED"):
        ddl=f"CREATE TABLE t(id INTEGER PRIMARY KEY,a INT,b TEXT,c INT AS (a*2) {mode});"+rows
        for i,change in enumerate(("RENAME COLUMN a TO z", "RENAME COLUMN c TO newc",
                                  "DROP COLUMN a","DROP COLUMN b","DROP COLUMN c",
                                  "ADD COLUMN extra TEXT DEFAULT 'ok'", "ADD COLUMN x INT AS (c+4)",
                                  "RENAME COLUMN a TO c","RENAME c TO \"the result\"")):
            yield alter(f"{mode}-{i}",ddl,change)
        yield "markers-"+mode,[ddl,'BEGIN; ALTER TABLE t RENAME a TO "n"; ALTER TABLE t ADD x INT;'+view+' ROLLBACK;',view,
            "BEGIN;SAVEPOINT m; ALTER TABLE t DROP COLUMN c; ROLLBACK TO m; RELEASE m; COMMIT;",view]
    for i,ddl in enumerate(("g INT AS(missing+1)","g INT AS(a+1) NOT NULL","g INT AS(NULL) NOT NULL",
                            "g INT AS (a+1) STORED","g INT AS (a+1) UNIQUE","g INT AS (a+1) DEFAULT 3",
                            "g INT CHECK(missing>0)","g INT CHECK(a>4)","g INT DEFAULT (abs(4))",
                            "g TEXT COLLATE noSuchCollation","g INT AS (sum(a))","g INT AS (random())",
                            "g INT AS (g+1)","g TEXT NOT NULL DEFAULT NULL","g INT DEFAULT (-4)",
                            "g INT REFERENCES p(id)", "a TEXT", "g INT NOT NULL DEFAULT 9")):
        yield alter(f"add-{i}",schema+rows,"ADD COLUMN "+ddl)
    for i,extra in enumerate(("CREATE VIEW v AS SELECT a AS a FROM t;",
                              "CREATE VIEW v AS SELECT x.a FROM t AS x;",
                              "CREATE VIEW v AS SELECT t.a FROM t;",
                              "CREATE VIEW v AS SELECT a,b FROM t WHERE a>0;",
                              "CREATE INDEX ix ON t(a);",
                              "CREATE INDEX ix ON t(b) WHERE a>0;",
                              "CREATE INDEX ix ON t(a+1);",
                              "CREATE TRIGGER tr AFTER UPDATE OF a ON t BEGIN SELECT old.a,new.a; END;",
                              "CREATE TABLE u(x REFERENCES t(a));",
                              "CREATE VIEW v AS SELECT b AS a FROM t;",
                              "CREATE TABLE log(a INT); CREATE TRIGGER tr AFTER INSERT ON t BEGIN INSERT INTO log(a) VALUES(NEW.a); END;")):
        for j,change in enumerate(("RENAME a TO v2","DROP COLUMN a","RENAME TO renamed")):
            yield alter(f"dep-{i}-{j}",schema+rows+extra,change,info)
    for i,definition in enumerate(("a INT UNIQUE,b TEXT","a INT PRIMARY KEY,b TEXT","a INT,b TEXT,UNIQUE(a)",
                                    "a INT,b TEXT,PRIMARY KEY(a,b)","a INT,b TEXT,CHECK(a>0)",
                                    "a INT,b TEXT,FOREIGN KEY(a) REFERENCES p(id)", "a INT,b TEXT, CHECK(b IS NOT NULL)",
                                    "a INT,b TEXT, UNIQUE(a,b)", "a INT,b TEXT CHECK(length(b)>0)")):
        ddl="CREATE TABLE t("+definition+");"
        for j,change in enumerate(("DROP a","DROP b","ADD x INT DEFAULT 3","RENAME a TO renamed")):
            yield alter(f"constraint-{i}-{j}",ddl,change)
    for i,change in enumerate(("RENAME TO t","RENAME TO sqlite_internal","RENAME a TO b","RENAME absent TO other",
                               "DROP missing","DROP COLUMN id","ADD COLUMN","RENAME TO","RENAME COLUMN a",
                               "DROP COLUMN","RENAME COLUMN a TO","RENAME COLUMN a TO where")):
        yield alter(f"error-{i}",schema,change,info)
    for i,name in enumerate(("x","t","length","INT","text","abs")):
        ddl=f"CREATE TABLE t({name} INT,b TEXT,g INT AS (length(b)+abs({name}))); INSERT INTO t VALUES(1,'Hi');"
        yield alter(f"functions-{i}",ddl,f"RENAME {name} TO replacement")
    for i,alteration in enumerate(("ADD COLUMN d TEXT DEFAULT 'xyz'","RENAME a TO z","DROP COLUMN b")):
        yield f"transaction-{i}",[schema+rows,"BEGIN;ALTER TABLE t "+alteration+";"+view+"ROLLBACK;",view,
                                  "BEGIN;ALTER TABLE t "+alteration+";COMMIT;",view]


def run(exe,path,sql):
    p=subprocess.run([exe,"test.db"],cwd=path,input=(sql+"\n").encode(),capture_output=True,timeout=10)
    return dict(status=p.returncode,stdout=p.stdout,stderr=p.stderr,
                files={f.name:f.read_bytes() for f in path.iterdir() if f.is_file()})


def mismatch(a,b):
    if a==b:return {}
    if isinstance(a,int):return [a,b]
    if isinstance(a,dict):
        return {k:mismatch(a.get(k,b""),b.get(k,b"")) for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)}
    at=next((k for k,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    return [at,repr(a[at:at+95]),repr(b[at:at+95])]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('sqlite',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    fails=[]
    count=0
    histories=0
    for name,steps in cases():
        histories+=1
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            for i,sql in enumerate(steps):
                count+=1
                left=run(args.sqlite.resolve(),Path(a),sql)
                right=run(args.bloodlite.resolve(),Path(b),sql)
                if left!=right:
                    fails.append(dict(name=name,step=i,sql=sql,differences=mismatch(left,right)))
    report=dict(histories=histories,exact=count-len(fails),steps=count,failures=fails)
    if args.report:args.report.write_text(json.dumps(report,indent=2)+"\n")
    print(f"{count-len(fails)}/{count} exact steps across {histories} histories")
    print(", ".join(dict.fromkeys(f["name"] for f in fails)))
    return int(bool(fails))


if __name__=="__main__":
    raise SystemExit(main())
