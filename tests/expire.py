#!/usr/bin/env python3
"""Compare expiry in real statements, each file at each stop and subsequent restarts."""
from pathlib import Path
import hashlib, json, sys, tempfile
from shell_controls import session, SEED, CLOSE
from open_gaps import info

def cases():
    atoms = ["NULL", "0", "1", "-1", "3.25", "-0.0", "1e13", "9223372036854775807",
             "-9223372036854775808", "'str'", "'雪'", "''", "x'00FF01'", "x''", "'a'||char(0)||'b'",
             "json('[1]')", "jsonb('[2]')", "char(10)", "zeroblob(4)"]
    for i, atom in enumerate(atoms):
        yield f"value-{i}", f"SELECT quote(expire({atom})),typeof(expire({atom},0)),hex(expire({atom},1)),subtype(expire({atom}));"
    for i, query in enumerate([
        "SELECT * FROM pragma_function_list WHERE name='expire';", "SELECT expire();",
        "SELECT expire(1,2,3);", "SELECT EXPIRE(1),[expire](2),\x22Expire\x22(3),expire(4,5);",
        "SELECT expire(shell_putsnl(7),shell_putsnl(8));", "SELECT expire(1,abs(-9223372036854775808));",
        "SELECT expire(json('[1]')),json_array(expire(json('[]')));",
        "SELECT expire(x) FROM t;", "SELECT sum(expire(x)) FROM t;", "SELECT expire(x) FROM t ORDER BY x DESC;",
        "SELECT x FROM t WHERE expire(x)>4;", "SELECT expire(x,0) FROM t LIMIT 1;",
        "SELECT x FROM t WHERE x=expire(4);", "SELECT expire(1),(SELECT 4);",
        "SELECT 1 WHERE expire(1);", "SELECT expire(9), (SELECT sum(x) FROM t);",
        "SELECT (SELECT sum(x) FROM t), expire(9);", "SELECT expire(7), (SELECT x FROM t LIMIT 0);",
        "SELECT expire(7), (SELECT count(*) FROM t WHERE 0);",
        "SELECT expire(8) UNION ALL SELECT x FROM t;",
        "SELECT x FROM t WHERE expire(1);", "SELECT * FROM t WHERE expire(0);",
        "SELECT count(*) FROM t WHERE expire(0);", "SELECT count(*) FROM t WHERE expire(1);",
        "SELECT 1 FROM t WHERE expire(1) AND x=4;", "SELECT x FROM t LIMIT expire(1);",
        "SELECT x FROM t LIMIT expire(0);", "SELECT * FROM t WHERE rowid=expire(1);",
        "SELECT CASE WHEN 0 THEN expire(9) END,(SELECT sum(x) FROM t);",
        "SELECT expire(1),expire(2,1),(SELECT count(*) FROM t);",
        "SELECT expire(1),EXISTS(SELECT 1 FROM t);",
        "SELECT (SELECT expire(1)),(SELECT sum(x) FROM t);",
        "SELECT (SELECT expire(x) FROM t),(SELECT x FROM t);",
        "SELECT expire(x), (SELECT count(*) FROM t) FROM t;",
        "SELECT expire(1), (SELECT count(*) FROM sqlite_schema);",
    ]):
        yield f"read-{i}", query
    for i, statement in enumerate([
        "INSERT INTO t VALUES(expire(9));", "INSERT INTO t VALUES(expire(9)),(10);",
        "INSERT INTO t VALUES(expire(3)) RETURNING x;",
        "INSERT INTO t VALUES(expire(3)),(4) RETURNING x;",
        "UPDATE t SET x=expire(x+1);", "DELETE FROM t WHERE expire(x)=5;",
        "UPDATE t SET x=5 WHERE expire(1);", "DELETE FROM t WHERE expire(1);",
        "INSERT INTO t SELECT expire(x) FROM t;", "INSERT INTO t SELECT expire(x) FROM t WHERE x>99;",
        "INSERT INTO t SELECT expire(x) FROM t LIMIT 0;", "INSERT INTO t SELECT expire(1);",
        "CREATE TABLE u(a); INSERT INTO u SELECT expire(x) FROM t; SELECT * FROM u;",
        "CREATE TABLE u(a); INSERT INTO u SELECT expire(x) FROM t RETURNING a;",
        "CREATE TABLE u AS SELECT expire(5) AS v;",
        "CREATE TABLE u AS SELECT expire(5,1) AS v;", "CREATE TABLE u AS SELECT expire(5,2) AS v;",
        "BEGIN; INSERT INTO t VALUES(6); INSERT INTO t SELECT expire(x) FROM t;\nCOMMIT;",
        "BEGIN; INSERT INTO t VALUES(expire(7)); ROLLBACK;",
        "BEGIN; INSERT INTO t VALUES(expire(7)); COMMIT;",
        "SAVEPOINT a; INSERT INTO t VALUES(6); INSERT INTO t SELECT expire(x) FROM t;\nROLLBACK TO a; RELEASE a;",
        "INSERT INTO t SELECT CASE WHEN x=5 THEN expire(x) ELSE x END FROM t;",
        "INSERT INTO t SELECT CASE WHEN x=99 THEN expire(x) ELSE x END FROM t;",
    ]):
        yield f"write-{i}", statement+"\nSELECT changes(),total_changes(),last_insert_rowid();"
    for i, mode in enumerate(["-3", "-2", "-1", "0", "1", "2", "3", "100", "4294967296",
                              "4294967295", "4294967297", "NULL", "'ok'", "'1'", "0.5", "1.5", "x'31'"]):
        yield f"mode-{i}", f"SELECT expire(4,{mode}),(SELECT sum(x) FROM t);\nINSERT INTO t SELECT expire(x,{mode}) FROM t;"
    prefix = "CREATE TEMP TABLE s(y);INSERT INTO s VALUES(17);ATTACH ':memory:' AS aux;CREATE TABLE aux.u(z);INSERT INTO aux.u VALUES(33);\n"
    for m in ["",",-1",",0",",1",",2",",3"]:
        for name in ['t','main.t','s','temp.s','aux.u']:
            yield f"slot-{m}-{name}", prefix+f"SELECT expire(1{m}),(SELECT count(*) FROM {name});"
        yield f"temp-write-{m}", prefix+f"INSERT INTO s SELECT expire(y{m}) FROM s;\nSELECT count(*) FROM s;"
    for mode in ["OFF","ON"]:
        for i, statement in enumerate([
            "CREATE VIEW v AS SELECT expire(x) FROM t;\nSELECT * FROM v;",
            "CREATE VIEW v AS SELECT expire(x,1) FROM t;\nSELECT * FROM v;",
            "CREATE TABLE u(a CHECK(expire(a)));",
            "CREATE TABLE d(a DEFAULT(expire(3)));\nINSERT INTO d DEFAULT VALUES;",
            "CREATE TABLE d(a DEFAULT(expire(3)));\nINSERT INTO d VALUES(4);",
            "CREATE TABLE d(a,b AS (expire(a)));",
            "CREATE INDEX idx ON t(expire(x));",
            "CREATE INDEX idx ON t(expire(x,2));",
            "CREATE INDEX idx ON t(x) WHERE expire(x);",
            "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT expire(new.x); END;\nINSERT INTO t VALUES(9);",
            "CREATE TRIGGER tr BEFORE INSERT ON t WHEN expire(new.x) BEGIN SELECT 1; END;\nINSERT INTO t VALUES(9);",
            "CREATE TABLE u(a); CREATE TRIGGER tr AFTER INSERT ON t BEGIN INSERT INTO u VALUES(expire(new.x)); END;\nINSERT INTO t VALUES(9);",
            "CREATE TABLE u(a); CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT expire(new.x); INSERT INTO u VALUES(1); END;\nINSERT INTO t VALUES(9);",
        ]):
            yield f"schema-{mode}-{i}", "PRAGMA trusted_schema="+mode+";\n"+statement

def main():
    a,b,report = map(lambda x:Path(x).resolve(),sys.argv[1:4])
    results=[]
    for name,query in cases():
        for readonly in ([False,True] if name.startswith('read-') else [False]):
            db=['case.db']
            steps=[(db,SEED),((['-readonly'] if readonly else [])+db,query+"\nSELECT x FROM t ORDER BY rowid;"),(db,CLOSE)]
            errors=[]
            with tempfile.TemporaryDirectory() as parent:
                wd=Path(parent)/'probe'
                expected=session(a,wd,steps)
                wd.rename(wd.parent/'reference')
                actual=session(b,wd,steps)
                for step,(x,y) in enumerate(zip(expected,actual,strict=True)):
                    for key in sorted(set(x)|set(y)):
                        ref=x.get(key); got=y.get(key)
                        if ref==got: continue
                        def detail(v):
                            return None if v is None else dict(length=len(v),sha256=hashlib.sha256(v).hexdigest(),
                                prefix=repr(v[:150]))
                        errors.append(dict(step=step,key=key,expected=detail(ref),actual=detail(got)))
            entry=dict(name=name+('-readonly' if readonly else ''),sql=query,errors=errors)
            results.append(entry)
            if errors: print(entry['name'],errors[0]['key'],errors[0]['step'])
    passed=sum(not row['errors'] for row in results)
    report.write_text(json.dumps(dict(reference=info(a.read_bytes()),subject=info(b.read_bytes()),passed=passed,failed=len(results)-passed,
        cases=results,steps=3*len(results)),indent=2)+'\n')
    print(f'{passed}/{len(results)} histories passed, {3*len(results)} launches each')
    return int(passed!=len(results))

if __name__=='__main__':
    raise SystemExit(main())

