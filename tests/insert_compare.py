#!/usr/bin/env python3
"""Compare cross-schema INSERT ... SELECT against the isolated reference CLI."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    setup="ATTACH ':memory:' AS aux;ATTACH ':memory:' AS side;"
    core="CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);"
    yield 'copy',[setup+core+'CREATE TABLE aux.q(s);INSERT INTO aux.q SELECT label FROM t;SELECT * FROM aux.q;','SELECT * FROM t;']
    data="(1,'berlin',x'0002'),(2,'Paris',x'80ff'),(3,'NY',NULL),(4,NULL,x''),(5,'α'||char(0)||'β',x'10')"
    report="SELECT changes(),total_changes(),last_insert_rowid();"
    for src,dst in [('main','aux'),('aux','main'),('main','temp'),('temp','main'),('aux','temp'),('temp','aux'),('aux','side'),('side','aux')]:
        reads=f'CREATE TABLE {src}.s(k INTEGER PRIMARY KEY,v TEXT,b BLOB);INSERT INTO {src}.s VALUES{data};'
        writes=f'CREATE TABLE {dst}.d(i INTEGER PRIMARY KEY,w TEXT,z BLOB);'
        pre=setup+reads+writes
        show=f'SELECT i,hex(w),typeof(w),hex(z),typeof(z) FROM {dst}.d ORDER BY i;'
        reopen="SELECT type,name FROM sqlite_schema ORDER BY name;"
        if dst=='main':
            reopen+=show
        for source in ['s',src+'.s']:
            for target in ['d',dst+'.d']:
                for how in ['INSERT','INSERT OR IGNORE','REPLACE','INSERT OR REPLACE']:
                    sql=f'{how} INTO {target}(w,z,i) SELECT v,b,k FROM {source} ORDER BY k DESC;'
                    yield 'named',[pre+sql+report+show,reopen]
                for select in [f'SELECT * FROM {source}',f'SELECT k+20,upper(v),b FROM {source} WHERE k<>3',
                               f'SELECT s.k,s.v,s.b FROM {source} AS s WHERE k>1 ORDER BY k LIMIT 2 OFFSET 1',
                               f'SELECT * FROM (SELECT * FROM {source} WHERE k>2) ORDER BY k',
                               f'SELECT * FROM {source} WHERE k=0',f'SELECT * FROM {source} WHERE k<3 UNION ALL SELECT * FROM {source} WHERE k>3']:
                    yield 'select',[pre+f'INSERT INTO {target} {select} RETURNING i,hex(w),hex(z);'+report+show,reopen]
        sql=f'INSERT INTO {dst}.d SELECT * FROM {src}.s;'
        for before,after in [('BEGIN;','ROLLBACK;'),('BEGIN;','COMMIT;'),('SAVEPOINT one;','ROLLBACK TO one;RELEASE one;')]:
            yield 'transaction',[pre+before+sql+after+report+show,reopen]
        for how in ['INSERT OR IGNORE','INSERT OR REPLACE','INSERT','INSERT OR FAIL']:
            stmt=f"{how} INTO {dst}.d SELECT * FROM {src}.s;"
            yield 'conflict',[pre+f"INSERT INTO {dst}.d VALUES(2,'old',NULL);\n"+stmt+'\n'+report+show,reopen]
        for stmt in [f'INSERT INTO {dst}.d SELECT k,v FROM {src}.s WHERE 0',f'INSERT INTO {dst}.d(i) SELECT k,v FROM {src}.s',
                     f'INSERT INTO {dst}.d(gone) SELECT v FROM {src}.s',f'INSERT INTO {dst}.gone SELECT v FROM {src}.s',
                     f'INSERT INTO {dst}.d(i) SELECT k FROM {src}.gone',f'INSERT INTO {dst}.d(i) SELECT xyz FROM {src}.s',
                     f'INSERT INTO {dst}.d(i) SELECT k FROM other.s',f'INSERT INTO unknown.d(i) SELECT k FROM {src}.s']:
            yield 'errors',[pre+'\n'+stmt+';\n'+show,reopen]
        for select in [f'SELECT {src}.s.k,{src}.s.v,{src}.s.b FROM {src}.s',
                       f'SELECT a.k,b.v,a.b FROM {src}.s a JOIN {src}.s b ON b.k=a.k',
                       f'WITH x AS (SELECT * FROM {src}.s) SELECT * FROM x']:
            yield 'scope',[pre+f'INSERT INTO {dst}.d {select};'+report+show,reopen]
    shadow=setup+"CREATE TABLE main.t(x);CREATE TABLE aux.t(x);CREATE TABLE temp.t(x);CREATE TABLE side.q(x);INSERT INTO main.t VALUES(1);INSERT INTO aux.t VALUES(2);INSERT INTO temp.t VALUES(3);"
    for src in ['main.t','temp.t','aux.t','t']:
        for dst in ['main.t','temp.t','aux.t','side.q','t']:
            yield 'shadow',[shadow+f'INSERT INTO {dst} SELECT x+10 FROM {src};SELECT * FROM main.t;SELECT * FROM temp.t;SELECT * FROM aux.t;SELECT * FROM side.q;','SELECT * FROM t;']
    for selection in ['SELECT a.x,b.x FROM main.t a JOIN aux.t b','SELECT a.x,b.x FROM main.t a,aux.t b','SELECT main.t.x,aux.t.x FROM main.t JOIN aux.t']:
        yield 'join',[shadow+f'CREATE TABLE aux.r(a,b); INSERT INTO aux.r {selection};SELECT * FROM aux.r;']
    for scope in ['main','aux','temp']:
        yield 'view',[setup+f"CREATE TABLE {scope}.t(x);INSERT INTO {scope}.t VALUES(12);CREATE VIEW {scope}.v AS SELECT x*2 AS y FROM t;CREATE TABLE side.r(y);INSERT INTO side.r SELECT y FROM {scope}.v;SELECT * FROM side.r;"]
    yield 'quoted',[setup+"CREATE TABLE aux.\"$quote\"(\"from\");INSERT INTO aux.\"$quote\" VALUES('ok');CREATE TABLE main.\"$out\"(\"to\");INSERT INTO main.\"$out\"(\"to\") SELECT \"from\" FROM aux.\"$quote\";SELECT * FROM main.\"$out\";"]
    yield 'catalog',[setup+core+"CREATE TABLE aux.q(s);INSERT INTO aux.q SELECT name FROM main.sqlite_schema WHERE type='table';SELECT * FROM aux.q;"]


def run(exe,root,sql):
    p=subprocess.run([exe,'data.db'],cwd=root,input=(sql+'\n').encode(),capture_output=True,timeout=25)
    return (p.returncode,p.stdout,p.stderr,{f.name:f.read_bytes() for f in root.iterdir() if f.is_file()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=5)
    args=parser.parse_args()
    programs=[x.resolve() for x in [args.sqlite3,args.bloodlite]]
    total=Counter()
    fail=Counter()
    for name,steps in cases():
        if args.group and name not in args.group.split(','):
            continue
        total[name]+=1
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            for n,sql in enumerate(steps):
                a,b=[run(exe,Path(root),sql) for exe,root in zip(programs,[left,right])]
                if a!=b or a[0]<0 or b[0]<0:
                    fail[name]+=1
                    if fail[name]<=args.examples:
                        print('FAIL',name,total[name],n,steps[-1][:90],repr(a[:3])[:120],repr(b[:3])[:120], 'files' if a[3]!=b[3] else '',flush=True)
                    break
    for name,n in total.items():
        print(f'{name} {n-fail[name]}/{n}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
