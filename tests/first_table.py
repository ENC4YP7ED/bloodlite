#!/usr/bin/env python3
"""Check initial table roots, typed catalog field widths, and fallbacks.
Run from an empty output directory. Supply both CLIs, oracle include
directory and library and a directory with the independent adapter.
"""
import json
from pathlib import Path
import tempfile
import sys
import compare, exec_compare, reopen_check


def declarations():
    yield 'integer', 'CREATE TABLE t(k INTEGER PRIMARY KEY, s TEXT, n)', 't'
    yield 'main','create TABLE IF NOT EXISTS main.t (a INTEGER);','t'
    yield 'strict','CREATE TABLE t(k INT, b BLOB, s TEXT) STRICT','t'
    yield 'escaped','/*q*/ CREATE TABLE "a""β" ("y" TEXT, [p] NOT NULL)','"a""β"'
    yield 'check','CREATE TABLE t(k INTEGER, n TEXT, CHECK(k > -100))','t'
    yield 'generated','CREATE TABLE t(a INT, b INT AS (a*2))','t'
    yield 'unique','CREATE TABLE t(k TEXT PRIMARY KEY, n UNIQUE)','t'
    yield 'foreign','CREATE TABLE t(n REFERENCES parent(k))','t'
    yield 'seq','CREATE TABLE t(id INTEGER PRIMARY KEY AUTOINCREMENT, n)','t'
    yield 'no-rowid','CREATE TABLE t(k INTEGER PRIMARY KEY) WITHOUT ROWID','t'
    yield 'as-select','CREATE TABLE t AS SELECT 1 AS n','t'
    yield 'multi','CREATE TABLE t(k); CREATE TABLE y(z);','t'
    for k in (1, 21, 22, 23, 24, 25, 30, 31, 32, 54, 57, 58, 59, 60, 61, 110, 125, 126, 128, 132, 134, 135, 136):
        name='m'*k
        yield 'name-'+str(k),'CREATE TABLE '+name+'(b)','"'+name+'"'
    for k in (27, 28, 29, 30, 31, 32, 62, 80, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 103, 105, 350, 361, 362, 363, 364, 365, 366, 367, 368, 369, 370):
        yield 'sql-'+str(k), "CREATE TABLE t(x DEFAULT '"+'s'*k+"')", 't'


def histories():
    for key,sql,name in declarations():
        read=['pSELECT name,rootpage,sql FROM sqlite_schema ORDER BY rowid','s','f']
        inspect=['pSELECT count(*) FROM '+name,'s','s','f']
        yield key,['x'+sql,'@']+read+inspect+['xBEGIN','xDROP TABLE '+name,'xROLLBACK','@']+inspect
    for i,op in enumerate(('xCREATE TABLE t(a,a)', 'xCREATE TABLE t(,a)', 'xCREATE TABLE t(x) STRICT')):
        yield 'fail-'+str(i), [op,'xCREATE TABLE t(id INTEGER PRIMARY KEY)','@']
    for i,pre in enumerate(('xPRAGMA page_size=512','xPRAGMA page_size=65536','xPRAGMA encoding="UTF-16le"',
            'xPRAGMA auto_vacuum=INCREMENTAL','xPRAGMA foreign_keys=ON','xPRAGMA defer_foreign_keys=ON')):
        yield 'setting-'+str(i),[pre,'xCREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT)','@',
            "xINSERT INTO t VALUES(2,'α')",'pSELECT x FROM t','s','s','f','@']


def file_cases():
    for width in (512,4096,65536):
        for key,sql,name in declarations():
            if width==65536 and key not in ('integer','check','strict','escaped','name-59','sql-365'): continue
            yield f'{width}-{key}',[
                compare.Step(f'PRAGMA page_size={width}; '+sql),
                compare.Step('SELECT name,rootpage,sql FROM sqlite_schema ORDER BY rowid; PRAGMA integrity_check;'),
                compare.Step('BEGIN; DROP TABLE '+name+'; ROLLBACK; SELECT count(*) FROM '+name+';')]


def main():
    if len(sys.argv)!=6:
        raise SystemExit('first_table.py reference-cli new-cli include-directory oracle.so compat-directory')
    ref,exe,include,lib,adapter=[Path(arg).resolve() for arg in sys.argv[1:]]
    src=Path(__file__).with_name('exec_probe.c').resolve()
    bad=[]
    n=steps=images=0
    with tempfile.TemporaryDirectory() as b:
        a,c=Path(b)/'oracle',Path(b)/'candidate'
        exec_compare.build(src,include,lib,a)
        exec_compare.build(src,adapter,adapter/'libbloodlite_compat.a',c)
        for tag,commands in histories():
            x,y=[exec_compare.trace(k,commands) for k in (a,c)]
            if x['status'] or x['stderr'] or not x['files']: raise RuntimeError(tag)
            n+=1
            images+=len(x['files'])
            steps+=len(commands)
            if x!=y:
                wrong=[k for k in x if x[k]!=y[k]]
                bad.append((tag,wrong))
                if len(bad)<=5:
                    print(tag,wrong)
                    for i,(l,r) in enumerate(zip(x['stdout'].splitlines(),y['stdout'].splitlines())):
                        if l!=r:
                            print(i,l[:140],r[:140])
                            break
    Path('first-native.json').write_text(json.dumps(dict(histories=n,records=steps,images=images,failures=bad),indent=2)+'\n')
    print(f'{n-len(bad)}/{n} native histories, {steps} records, {images} serialized images')
    sys.argv=sys.argv[:3]
    rc=reopen_check.main("first-table",file_cases(),"first-table.json")
    return int(bool(bad) or rc)

if __name__=='__main__':raise SystemExit(main())
