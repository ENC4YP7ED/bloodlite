"""Instruction listing and raw rows. Also compare every byte of the database."""
from pathlib import Path
import tempfile,sys,json
from compare import Step,run,digest
def cases():
    for ty in ['a,b','a INTEGER,b TEXT','a INTEGER PRIMARY KEY,b TEXT','a TEXT,b INTEGER PRIMARY KEY',
               'a INT,b REAL','a TEXT COLLATE NOCASE,b NUMERIC','a INT NOT NULL,b TEXT UNIQUE','a TEXT UNIQUE NOT NULL,b INT','a TEXT DEFAULT 13,b BLOB','a TEXT PRIMARY KEY,b TEXT']:
        for keys in [[],['a'],['b DESC'],['a,b DESC'],['a','b']]:
            ddl='CREATE TABLE t('+ty+');'+''.join(f'CREATE INDEX i{i} ON t({key});' for i,key in enumerate(keys))
            for stmt in ["VALUES (4,2)","VALUES (NULL,'one')","VALUES (-1,3.125)","(b) VALUES(7)","(a) VALUES(4)","(b,a) VALUES(3,10)","DEFAULT VALUES","VALUES ('',NULL)"]:
                yield ddl,"EXPLAIN INSERT INTO t "+stmt+";"
def main():
    a,b=[str(Path(n).resolve()) for n in sys.argv[1:3]]
    failures=[];total=0
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/'case.db'
        for ddl,q in cases():
            for mode in ['', '.explain off\n.mode quote\n']:
                total+=1
                sql=mode+ddl+"\n"+q+"\nSELECT count(*) FROM t;\n"
                outputs=[]
                for exe in (a,b):
                    path.unlink(missing_ok=True)
                    outputs.append(run(exe,Path(work),Step(sql,stdin=True),12))
                x,y=outputs
                if x!=y or x["exit"]:
                    actual=y["stdout"].splitlines()
                    expected=x["stdout"].splitlines()
                    first=next((k for k,(u,v) in enumerate(zip(expected,actual)) if u!=v),min(len(expected),len(actual)))
                    failures.append(dict(ddl=ddl,q=q,mode=mode,expected=str((expected+[b""])[first]),actual=str((actual+[b""])[first]),stderr=str(y["stderr"])[:100],db=x["db"]==y["db"]))
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(dict(total=total,passed=total-len(failures),failures=failures),indent=2))
    print(f"{total-len(failures)}/{total} exact listings and unchanged data")
    for f in failures[:4]:print(f)
    return int(bool(failures))
if __name__=="__main__": raise SystemExit(main())
