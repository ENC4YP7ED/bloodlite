"""Temporary schemas, statement-visible shell bindings and rollback."""
from pathlib import Path
import tempfile,sys,subprocess,json
from compare import Step,run,digest
def cases():
    commands=[".param init",".param clear",".param list",".param unset :v",
              ".param set :v 12",".param set :v 12\n.param set @k 'hello'\n.param set :v 9",
              ".param set :v 2\n.param unset :v",".param set :v 12\n.param clear",
              ".param set :v 3\nBEGIN;\n.param set :v 4\nROLLBACK;",
              ".param set :v 3\nSAVEPOINT a;\n.param set :v 4\nROLLBACK TO a; RELEASE a;",
              ".param set :v 3\nBEGIN;\n.param clear\nROLLBACK;",
              ".param set :v 3\nUPDATE temp.sqlite_parameters SET value=9 WHERE key=':v';",
              ".param set :v 3\nINSERT INTO temp.sqlite_parameters VALUES('@k',x'0002');",
              ".param set :v 3\nDELETE FROM temp.sqlite_parameters;",
              ".param set :v 3\nCREATE TEMP TABLE extra(z);",
              "CREATE TEMP TABLE t(k);\n.param set :v 3",
              "CREATE TEMP TABLE t(k);\n.param set :v 3\n.param clear\n.param set @k 4"]
    for i,pre in enumerate(commands):
        for j,q in enumerate(["SELECT changes(),total_changes(),last_insert_rowid(),:v,@k;",
                    "SELECT rowid,* FROM sqlite_temp_schema ORDER BY rowid;",
                    "SELECT rowid,* FROM sqlite_temp_master ORDER BY rowid;",
                    "SELECT * FROM sqlite_schema;",
                    "SELECT * FROM temp.sqlite_master;",
                    "SELECT key,value,typeof(value) FROM temp.sqlite_parameters;",
                    "SELECT * FROM sqlite_parameters;",
                    "PRAGMA table_info(sqlite_parameters);","PRAGMA temp.table_info(sqlite_parameters);",
                    ".param list"]):
            yield f"bind-{i}-{j}",pre+"\n"+q+"\n"
    main="CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');"
    for i,ddl in enumerate(["CREATE TEMP TABLE a AS SELECT * FROM t;",
                    "CREATE TEMP TABLE a AS SELECT k,label FROM t WHERE k>1;",
                    "CREATE TEMP TABLE a AS SELECT 1 AS n;",
                    "CREATE TEMPORARY TABLE a(x TEXT);INSERT INTO a VALUES('z');",
                    "BEGIN;CREATE TEMP TABLE a AS SELECT * FROM t;ROLLBACK;",
                    "CREATE TEMP TABLE a AS SELECT * FROM t;SAVEPOINT s;DELETE FROM a;ROLLBACK TO s;RELEASE s;"]):
        for j,q in enumerate(["SELECT name,type,sql FROM sqlite_temp_schema;","SELECT * FROM sqlite_master;",
                    "SELECT name,sql FROM temp.sqlite_master;","SELECT * FROM a;","PRAGMA temp.table_info(a);","SELECT name FROM sqlite_temp_master;"]):
            yield f"temp-{i}-{j}",main+"\n"+ddl+"\n"+q+"\n"
def main():
    a,b=[str(Path(n).resolve()) for n in sys.argv[1:3]]
    results=[]
    for name,sql in cases():
        with tempfile.TemporaryDirectory() as work:
            outputs=[]
            for exe in (a,b):
                path=Path(work)/"case.db"
                path.unlink(missing_ok=True)
                probe=[run(exe,Path(work),Step(sql,stdin=True),15),
                       run(exe,Path(work),Step("SELECT name,type FROM sqlite_master; SELECT name,type FROM sqlite_temp_schema; PRAGMA integrity_check;"),15)]
                outputs.append(probe)
            mismatches=[]
            for k,(expected,observed) in enumerate(zip(*outputs)):
                for field in ("exit","stdout","stderr","db"):
                    if expected[field]!=observed[field]:
                        mismatches.append((k,field,str(expected[field])[:180] if field!="db" else digest(expected[field]),str(observed[field])[:180] if field!="db" else digest(observed[field])))
            results.append(dict(name=name,failures=mismatches))
    errors=[r for r in results if r['failures']]
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(dict(total=len(results),passed=len(results)-len(errors),steps=len(results)*2,cases=results),indent=2))
    for r in errors[:5]:print(r)
    print(f"{len(results)-len(errors)}/{len(results)} transcripts matched, {2*len(results)} steps")
    return int(bool(errors))
if __name__=="__main__": raise SystemExit(main())
