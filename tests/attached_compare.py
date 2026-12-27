"""Reopen and compare main and attached files, unmodified streams, and exit status."""
from pathlib import Path
import tempfile,sys,subprocess,json
from open_gaps import info,execute
def cases():
    for name in ['x.db','second image.db','zürich.db']:
        attach=f"ATTACH DATABASE '{name}' AS a;"
        base=attach+"CREATE TABLE a.t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO a.t VALUES(3,'a'),(4,'b');"
        check=attach+"SELECT * FROM a.t ORDER BY k; SELECT type,name FROM a.sqlite_schema; DETACH DATABASE a;"
        yield 'basic',[base,check]
        for tag,sql in [
            ('empty',attach+"DETACH a;"),
            ('write',base+"DELETE FROM a.t WHERE k=3;DETACH a;"),
            ('update',base+"UPDATE a.t SET label='upd' WHERE k=4;"),
            ('rebind',base+"DETACH a;"+attach+"INSERT INTO a.t VALUES(7,'a');"),
            ('commit',base+"BEGIN;INSERT INTO a.t VALUES(10,'abc');INSERT INTO a.t VALUES(11,'def');COMMIT;"),
            ('rollback',base+"BEGIN;INSERT INTO a.t VALUES(8,'row');ROLLBACK;"),
            ('partial',base+"BEGIN;INSERT INTO a.t VALUES(7,'row');"),
            ('failure',base+"INSERT INTO a.t VALUES(3,'duplicate');"),
            ('conflict',base+"BEGIN;INSERT INTO a.t VALUES(3,'duplicate');"),
            ('locked',base+"BEGIN;DELETE FROM a.t; DETACH a;"),
            ('savepoint',base+"SAVEPOINT n;UPDATE a.t SET label='oops';ROLLBACK TO n;RELEASE n;"),
            ('join',base+"CREATE TABLE q(n);INSERT INTO q VALUES(4);SELECT n,label FROM q JOIN a.t ON q.n=t.k;"),
            ('both',base+"CREATE TABLE q(n);BEGIN;INSERT INTO q VALUES(5);INSERT INTO a.t VALUES(5,'c');COMMIT;")]:
            yield tag,[sql,check if tag!='empty' else attach+'SELECT name FROM a.sqlite_master;']
        yield 'main-to-aux',["CREATE TABLE q(x);INSERT INTO q VALUES(2),(4);",attach+"CREATE TABLE a.t(k INTEGER PRIMARY KEY,label TEXT);INSERT INTO a.t(label) SELECT x FROM q;DETACH a;",check]
        yield 'aux-to-main',[base,"CREATE TABLE copy(k,v);"+attach+"INSERT INTO copy SELECT * FROM a.t;","SELECT * FROM copy;"]
        yield 'three',[base+"ATTACH 'extra.db' AS b;CREATE TABLE b.log(x);INSERT INTO b.log VALUES(4);",attach+"ATTACH 'extra.db' AS b;SELECT * FROM b.log; SELECT * FROM a.t;"]
    yield "clone-exists",["CREATE TABLE z(k);INSERT INTO z VALUES('original');",".clone saved.db","DELETE FROM z;",".clone saved.db"]
def main():
    a,b=map(lambda p:str(Path(p).resolve()),sys.argv[1:3])
    cases_out=[]
    for i,(tag,scripts) in enumerate(cases()):
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            diffs=[]
            for j,sql in enumerate(scripts):
                x=execute(a,Path(left),sql);y=execute(b,Path(right),sql)
                for key in sorted(set(x)|set(y)):
                    if x.get(key)!=y.get(key):
                        diffs.append(dict(step=j,name=key,left=info(x.get(key)),right=info(y.get(key))))
                for db in Path(right).glob("*.db"):
                    if not db.stat().st_size:continue
                    p=subprocess.run([a,"-readonly",db,"PRAGMA integrity_check;"],capture_output=True,timeout=10)
                    assert (p.returncode,p.stdout,p.stderr)==(0,b"ok\n",b"") and db.read_bytes()==y[db.name]
            cases_out.append(dict(name=tag,steps=scripts,failures=diffs))
            if diffs:
                print(i,tag,[d['name'] for d in diffs],next((bytes.fromhex(d['right']['prefix']) for d in diffs if d['name']=='stderr'),b''))
    good=sum(not x["failures"] for x in cases_out)
    report=dict(total=len(cases_out),passed=good,steps=sum(len(x["steps"]) for x in cases_out),cases=cases_out)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2))
    print(f"{good}/{len(cases_out)} attachments and clones matched across {report['steps']} sessions")
    return int(good!=len(cases_out))
if __name__=="__main__":raise SystemExit(main())
