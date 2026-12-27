"""Differential storage tests: use the reference CLI only as a test oracle.

Run python3 tests/storage_matrix.py /path/to/sqlite3 /path/to/bloodlite
Comparison covers complete files, output streams and exit codes. Each CLI
reopens the other one's file. SQLite also checks every data and index page.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

cases=[
 'create table z(id integer primary key, h text unique); insert into z(h) values (\'b\'),(\'a\');create index y on z(id desc)',
 "create table t(a text primary key,b real unique,c text,unique(b,c));insert into t values('q',3.0,'e'),('y',3.1,'d'),('g',Null,'w'),('x',null,'x');",
 "create table t(a text unique); create table u(x text primary key,y text unique);insert into u values('A','2'),('a','1');",
 "create table p(k,v);insert into p values(1,'b'),(3,'a'),(2,'z');create unique index idx on p(v collate nocase desc,k);insert into p values(0,'C');",
 "create table a(k,v);create table b(k int unique); create unique index i on a(k,v);insert into a values(1,'a'),(null,'a'),(null,'a');",
 "create table t(a text unique);insert into t values('z'),('d'),('k');update t set a='c' where a='d';",
 "create table t(a text unique);insert into t values('z'),('d'),('k');delete from t where a='d';",
 "create table t(a text unique);insert into t values('"+'q'*1700+"');",
 "create table t(a text);insert into t values('"+'q'*9200+"');create index i on t(a);",
 "create table a(x text unique); insert into a values('abc'); create table b(x);create index j on a(x desc);insert into a values('x');",
 "create table z(id integer primary key autoincrement, h text unique);",
 "create table a(q text unique); insert into a values('q'),('z'),('d'),('r');drop table a;",
 "create table a(q text unique); insert into a values('q'),('z'),('d'),('r');drop table a; create table b(x);",
 "create table a(q text unique); insert into a values('q'),('z'),('d'),('r');drop table a; create table b(x unique);",
 "create table a(q text); create index i on a(q);insert into a values('q'),('z'),('d'),('r');drop index i;",
 "create table a(q text); create index i on a(q);insert into a values('q'),('z'),('d'),('r');drop index i;create index j on a(q desc);",
 "create table a(q text);create table b(r);create table c(s);drop table b;create table d(z);",
 "create view v as select 1 as q; create table p(x);create trigger t after insert on p begin insert into p(x) values(2); end;",
 "create table t(a text unique);insert into t values('z'),('d'),('k');delete from t where a='d';insert into t values('e');",
 "create table t(a text unique);insert into t values('z'),('d'),('k');update t set a='hello world' where a='d';",
 "create table t(a text unique);insert into t values('z'),('d'),('k');update t set a='a' where a='z';",
 "create table t(a text unique);insert into t values('z'),('d'),('k');delete from t;",
 "create table t(a text unique);insert into t values('z'),('d'),('k');delete from t;insert into t values ('z');",
 "create table t(a text unique);insert into t values('z'),('d'),('k');delete from t where a='k';",
 "create table a(q text); insert into a values('q'),('z'),('d'),('r');drop table a; create table b(x);",
 "create table a(q text); create index i on a(q);insert into a values('q'),('z'),('d'),('r');drop index i;create index j on a(q desc);",
 "create table a(q text); create index i on a(q);insert into a values('q'),('z'),('d'),('r');drop index i;create table b(r);",
 "create table a(q text unique); insert into a values('q'),('z'),('d'),('r');drop table a; create table b(x);create table c(y);",
 "create table a(q text unique,r int unique); insert into a values('q',1),('z',2),('d',3),('r',4);drop table a; create table b(x);",
 "create table a(q text unique,r int unique); insert into a values('q',1),('z',2),('d',3),('r',4);drop table a; create table b(x unique);",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10)",
 "create table t(a integer primary key,b real) without rowid;insert into t values(3,3),(1,2),(4,10)",
 "create table t(a text,b integer,c real,primary key(b desc,a)) without rowid;insert into t values('q',2,3),('a',2,2),('x',5,10); create index ix on t(c,b)",
 "create table t(a text,b integer unique,c real unique,primary key(b desc,a)) without rowid;insert into t values('q',1,3),('a',2,2),('x',5,10); create index ix on t(c,b)",
 "create table t(a text primary key,b text unique) without rowid; insert into t values('x','q'),('y','d');",
 "create table t(a integer primary key) without rowid; insert into t values(0),(1),(2);",
 "create table t(a text collate nocase primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);create index ix on t(a collate binary);create index i on t(b);",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);delete from t where a='a';",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);update t set b=6 where a='a';",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);update t set b=98 where a='q';",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);insert into t values('b',22);",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);create index i on t(b);insert into t values('b',22);",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',3),('x',3);create index i on t(b);",
 "create table t(a text primary key,b real) without rowid;insert into t values('"+'q'*11000+"',3);",
 "create table t(a text primary key,b real) without rowid;insert into t values('q',3),('a',2),('x',10);alter table t add c INT DEFAULT 5;",
 "create table t(x,y text, z real);insert into t values(1,'ok',4.5);alter table t drop column y;",
 "create table t(a,b);create index ix on t(b);alter table t rename column b to val;alter table t rename to demo;",
 "create table a(q text);create table b(y);insert into a values(1);drop table a;create table c(z);",
 "create table t(a integer primary key,b text unique);insert into t values(3,'a'),(4,'b');replace into t values(4,'a');",
 "create table a(k integer primary key autoincrement,n text unique);insert into a(n) values('abc'),('foo');delete from a where k=2;insert into a(n) values('def');",
 "create table t(k text, v real);create index ix on t(k) where v>0;insert into t values('q',3),('a',-3),('d',2);",
 "create table t(k text);create index ix on t(lower(k));insert into t values('ABC'),('xy'),('Q');",
 "create table t(k text, v text as (lower(k)) stored);create index ix on t(v);insert into t(k) values('ABC'),('xy'),('Q');",
]


def statements():
    seen = set()
    for sql in cases:
        if sql not in seen:
            seen.add(sql)
            yield sql
    for width in [512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]:
        setup = f"pragma page_size={width};"
        text = "x" * (width * 2 + 36)
        for sql in [
            "create table t(v);",
            "create table t(v); insert into t values(3.0),(1),(NULL),('hello');",
            "create table t(v text unique, n int); create index ix on t(n desc); insert into t values('q',3),('a',2),('b',1);delete from t where n=2; insert into t values('c',4);",
            "create table t(v text primary key,n int) without rowid; insert into t values('x',7),('y',8);",
            f"create table t(v text);insert into t values('{text}');",
            f"create table t(v text);insert into t values('{text}');create index ix on t(v);",
            f"create table t(v text unique);insert into t values('{text[:width//2]}');",
            "create table t(v text unique);drop table t;create table q(v);",
        ]:
            yield setup + sql
    for encoding in ["UTF-8", "UTF-16LE", "UTF-16BE"]:
        for width in [512, 4096, 65536]:
            for sql in [
                "create table t(v);",
                "create table t(v);insert into t values(3.0),(1),(NULL),('hello');",
                "create table t(v text unique, n int); create index ix on t(n desc); insert into t values('q',3),('a',2),('b',1);delete from t where n=2; insert into t values('c',4);",
                "create table t(v text primary key,n int) without rowid; insert into t values('abc',7),('α',8),('𐍈',9),('漢字',10),('é',11),('😀',12);",
                "create table t(v text);insert into t values('"+'Ω😀'*700+"');",
                "create table t(v text);insert into t values('"+'Ω😀'*700+"'); create index ix on t(v);",
                "create table t(v text unique);insert into t values('"+'漢'*800+"');",
                "create table t(v text unique);drop table t;create table q(v);",
                "create table t(v text); insert into t values('abc'),('α'),('𐍈'),('漢字'),('é'),('😀'); create index ix on t(v);",
                "create table \"βȳ漢\"(v text unique); insert into \"βȳ漢\" values('abc'),('α'),('𐍈'),('漢字'),('é'),('😀');",
            ]:
                yield f"pragma page_size={width};pragma encoding='{encoding}';" + sql
    yield "create table t(a,b);create view v as select a,b from t;alter table t rename column b to n;select * from sqlite_schema;"
    yield "create table t(a,b);create view v as select a,b from t;alter table t rename column b to n;insert into t values(1,2);"
    for width in [512, 1024]:
        rows = ",".join(f"('{x:05}')" for x in range(1, 151))
        yield f"pragma page_size={width};create table t(v text unique);insert into t values{rows};"
    for n in [302, 449, 595, 1200, 2500]:
        rows = ",".join(f"('x{j:05}')" for j in range(n))
        yield "create table x(k text unique);insert into x values" + rows + ";"
    for n in [56, 57, 58, 86, 87, 100, 115, 130, 170, 200]:
        defs = "".join(f"create table t{i:03}(k integer primary key,v text);" for i in range(1, n+1))
        yield "begin;" + defs + "commit;"
    for how in ["before", "after", "unique"]:
        for n in [324, 325, 400, 480, 500, 630, 640, 700, 1100, 2100, 3000, 5000]:
            rows = ",".join(f"('{x:05}')" for x in range(1, n+1))
            table = "create table t(v text" + (" unique" if how == "unique" else "") + ");"
            index = "create index ix on t(v);"
            insert = "insert into t values" + rows + ";"
            yield table + (index if how == "before" else "") + insert + (index if how == "after" else "")

    # A full table leaf per row forces an interior split with a small script.
    item = "('" + "x" * 2500 + "')"
    for n in [525, 528, 620]:
        yield "create table t(v text);insert into t values " + ",".join([item] * n) + ";"


def execute(exe, path, sql):
    if len(sql) > 16000:
        run = subprocess.run([exe, str(path)], input=sql.encode(), capture_output=True, timeout=30)
    else:
        run = subprocess.run([exe, str(path), sql], capture_output=True, timeout=30)
    return run.returncode, run.stdout, run.stderr


def compare(oracle, subject, sql):
    with tempfile.TemporaryDirectory() as work:
        ref, db = (Path(work) / x for x in ("ref.db", "test.db"))
        expected = execute(oracle, ref, sql)
        produced = execute(subject, db, sql)
        bad = []
        if expected != produced or expected[0]:
            bad.append("process")
        a = ref.read_bytes() if ref.is_file() else b""
        b = db.read_bytes() if db.is_file() else b""
        diff = None
        if not a or a != b:
            bad.append("database")
            diff = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        if execute(oracle, db, "pragma integrity_check;") != (0, b"ok\n", b""):
            bad.append("integrity")
        for path in [ref, db]:
            if execute(subject, path, "select 1;") != (0, b"1\n", b""):
                bad.append("reopen-" + path.stem)
        query = sql if len(sql)<16000 else sql[:120]+"…"
        return {"sql": query, "sql_size": len(sql), "failed": bad, "offset": diff,
                "reference_bytes": len(a), "subject_bytes": len(b),
                "stderr": produced[2].decode(errors="replace")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle")
    parser.add_argument("subject")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    results = []
    for i, sql in enumerate(statements()):
        result = compare(args.oracle, args.subject, sql)
        results.append(result)
        if result["failed"]:
            print(i, result["failed"], result["offset"], sql[:100], result["stderr"][:150])
    if args.report:
        args.report.write_text(json.dumps(results, indent=2), encoding="utf-8")
    passed = sum(not r["failed"] for r in results)
    print(f"{passed} passed, {len(results)-passed} failed")
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
