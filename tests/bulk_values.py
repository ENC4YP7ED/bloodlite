#!/usr/bin/env python3
"""Compare literal INSERTs, CLI diagnostics and the complete files after every reopen."""
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def quoted(text):
    return "'" + text.replace("'", "''") + "'"


def data(n, offset=0):
    return ','.join(f"({k},{k%20},{k*37%1009},'item-{k:06d}')" for k in range(offset+1,n+1+offset))


def cases():
    standard = 'CREATE TABLE t(k INTEGER PRIMARY KEY,bucket INTEGER,points INTEGER,label TEXT);'
    for n in (2, 20, 128, 500, 1000, 10000):
        yield 'bulk', [f'BEGIN;{standard}INSERT INTO t VALUES {data(n)};COMMIT;']
    for n in (2, 100, 500):
        yield 'reopen', [standard, f'INSERT INTO t VALUES {data(n)};', f'INSERT INTO t VALUES {data(n, n)};']
    text = ["", "''''", "hi; -- comment", "/* block */", "xy\t('),\n ('😀",
            "π'月", "Alice's", "A"*4000, "Café", "@hey ?1 :a", 'end;CREATE TABLE q(x);']
    for suffix in [';', '  ;', '', '\n;\n']:
        for sep in [',', ',\n', '\t,\r\n\t']:
            rows = sep.join(f"({k}, {quoted(v)})" for k,v in enumerate(text,1))
            yield 'quoted', [f'CREATE TABLE t(id INTEGER PRIMARY KEY,v TEXT); INSERT INTO t VALUES {rows}'+suffix]
    for decl in ['',' BLOB',' INTEGER',' NUMERIC',' REAL',' TEXT']:
        for literal in ["(0),(-1),(+00012),(- 12),(123456789012345678),(-999999999999999999),(NULL),(true),(fAlSe)",
                        "(''),('x'),('001'),('y''z'),('hello 😀'),('1e100'),('null'),('NULL')",
                        "(1),(-1),(NULL),('42'),(TRUE),('false'),('X'),(10)"]:
            yield 'affinity', ['CREATE TABLE t(x'+decl+');INSERT INTO t VALUES '+literal+';']
    for vals in ["(-3,'a'),(NULL,'b'),(NULL,'c'),(1,'ok')",
                 "(2,'a'),(1,'b'),(3,'c')", "(1,'a'),(2,'b'),(2,'c')",
                 "(NULL,'a'),(NULL,'b'),(NULL,'c')", "(0,'a'),(-5,'b'),(NULL,'c')",
                 "('1','a'),('3','b'),(NULL,'c')", "(1,NULL),(2,'b')"]:
        for ins in ['INSERT INTO t', 'INSERT OR IGNORE INTO t', 'REPLACE INTO t', 'INSERT INTO "t"(k,v)']:
            yield 'policy', [f'CREATE TABLE t(k INTEGER PRIMARY KEY,v TEXT NOT NULL);\n{ins} VALUES {vals};']
    for ddl in ['k INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT',
                'k INTEGER PRIMARY KEY, v TEXT UNIQUE', 'k INT, v TEXT CHECK(length(v)>0)',
                'k INTEGER PRIMARY KEY, v TEXT DEFAULT 7', 'k INTEGER PRIMARY KEY,v TEXT, n AS (k+1)',
                'k INTEGER PRIMARY KEY,v TEXT']:
        for mode in ['', ' STRICT']:
            yield 'constraints', [f"CREATE TABLE t({ddl}){mode}; INSERT INTO t VALUES (1,'a'),(2,'b'),(3,'c');"]
    for special in ["1+1", "(2)", "2.0", "2e0", "2_0", "?1", 'NULL', "x'ABCD'", "char(100)", "2/*tab*/",
                    "'x''y'", "9223372036854775807", "-9223372036854775808", "'abc' || 'def'", "2 --y\n"]:
        yield 'fallback', [f'CREATE TABLE t(v); INSERT INTO t VALUES (1),(2),({special});']
    for stmt in ["INSERT INTO t VALUES (1),(abs(-9223372036854775808),3);",
                 "INSERT INTO t(v) VALUES (1),(2,3);", "INSERT INTO t VALUES (1),(1,2);", "INSERT INTO t VALUES (1,2),(3);",
                 "INSERT INTO t VALUES (1),(2),;", "INSERT INTO t VALUES (1),(,);",
                 "INSERT INTO t VALUES (1),('unterminated);", "INSERT INTO t VALUES (1),(2unknown);",
                 "INSERT INTO t VALUES (1),(\n2);\nINSERT INTO t VALUES (nosuch);",
                 "INSERT INTO t VALUES ('a\nnewline'),('a''b');\nSELECT FROM t;"]:
        yield 'diagnostic', ['CREATE TABLE t(v);\n'+stmt]
    yield 'transaction', [f'BEGIN;{standard}INSERT INTO t VALUES {data(55)};COMMIT;',
                          f'BEGIN;INSERT INTO t VALUES {data(100,55)};ROLLBACK;']
    yield 'transaction', [standard+f'INSERT INTO t VALUES {data(21)};\n',
                          f'BEGIN;SAVEPOINT s;INSERT INTO t VALUES {data(11,21)};ROLLBACK TO s;RELEASE s;COMMIT;']
    yield 'transaction', ['PRAGMA count_changes=ON;CREATE TABLE t(x); INSERT INTO t VALUES (1),(2),(3);']
    yield 'trigger', ["CREATE TABLE t(x); CREATE TRIGGER a AFTER INSERT ON t BEGIN UPDATE t SET x=x*2 WHERE rowid=new.rowid; END;\nINSERT INTO t VALUES (3),(5),(7);"]
    yield 'trigger', ["CREATE TABLE t(x);CREATE TABLE s(x);CREATE TRIGGER a AFTER INSERT ON s BEGIN INSERT INTO t VALUES (1),(2); END;\nINSERT INTO s VALUES (3),(4);"]

    yield 'trigger', ["CREATE TABLE t(x);CREATE TABLE s(x);CREATE TRIGGER a AFTER INSERT ON s BEGIN INSERT INTO t VALUES (RAISE(IGNORE)),(7); END;\nINSERT INTO s VALUES (3),(4);"]


def run(exe, path, sql):
    proc = subprocess.run([exe,'case.db'],input=(sql+'\n').encode(),cwd=path,capture_output=True,timeout=30)
    files = {f.name:f.read_bytes() for f in path.iterdir() if f.is_file()}
    return proc.returncode,proc.stdout,proc.stderr,files


def main():
    exes = [Path(arg).resolve() for arg in sys.argv[1:3]]
    if len(exes)!=2 or exes[0].samefile(exes[1]):
        raise SystemExit('usage: bulk_values.py SQLITE_CLI BLOODLITE_CLI')
    os.environ.update(TZ='UTC', LC_ALL='C')
    total, bad = Counter(), Counter()
    for group, scripts in cases():
        total[group] += 1
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            for i, script in enumerate(scripts+['.mode quote\nSELECT rowid,* FROM t ORDER BY rowid; PRAGMA integrity_check;']):
                if i<len(scripts) and script.rstrip().endswith(';'):
                    script += '\nSELECT changes(),total_changes(),last_insert_rowid();'
                a,b = [run(exe,Path(root),script) for exe,root in zip(exes,[left,right])]
                if a==b and min(a[0],b[0])>=0:
                    continue
                bad[group] += 1
                if bad[group]<=4:
                    print('FAIL',group,total[group],i,repr(script[:140]))
                    for label,x,y in zip(('status','stdout','stderr','files'),a,b):
                        if x!=y:
                            print(label,repr(x)[:130],repr(y)[:130])
                break
    for name,n in total.items():
        print(f'{name} {n-bad[name]}/{n}')
    print(f'{total.total()-bad.total()} passed, {bad.total()} failed')
    return int(bool(bad.total()))


if __name__=='__main__':
    raise SystemExit(main())
