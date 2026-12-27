#!/usr/bin/env python3
"""Check SQL name-resolution and syntax precedence against a separate sqlite3 CLI."""
from collections import Counter
import argparse
from pathlib import Path
import tempfile
from open_gaps import execute

SETUP="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT); INSERT INTO t VALUES(4,'four'),(5,'five');"


def cases():
    tails=["'4'", " 'four'", " 'x''y'", " \"alias\"", " [alias]", " a", " 4", "?1", "?", ":n", "@arg", " $p"]
    for tail in tails:
        for name in ['missing','t.missing','k','t.k']:
            expr=name+tail
            yield 'where',f'SELECT * FROM t WHERE {expr}'
            yield 'projection',f'SELECT {expr} FROM t'
        for name in ['missing','k']:
            expr=name+tail
            yield 'order',f'SELECT * FROM t ORDER BY {expr}'
            yield 'group',f'SELECT count(*) FROM t GROUP BY {expr}'
            yield 'having',f'SELECT count(*) FROM t HAVING {expr}'
            yield 'limit',f'SELECT * FROM t LIMIT {expr}'
            yield 'nested',f'SELECT coalesce({expr},1) FROM t'
            yield 'nested',f'SELECT * FROM t WHERE ({expr})'
            yield 'join',f'SELECT x.a FROM t x JOIN t y ON x.k=y.k WHERE {expr}'
    for name in ['missing','k','t.missing','t.k']:
        for tail in [' AS x',' AS "new name"', " AS 'x'",' /* alias */ q',' AS [q]',' AS ?1',' AS 8', " 'q' other", " alias ?1"]:
            yield 'alias',f'SELECT {name}{tail} FROM t'
    for name in ['missing', 'k', 'unknown?1', "missing'4'", "k'4'", "t.missing /* x */ '4'"]:
        for expr in ['{} + 1','1 + {}','1 = {}','abs({})','CAST({} AS INTEGER)','{} IN (4,5)',
                     'k IN ({},4)','k BETWEEN {} AND 5','CASE WHEN {} THEN 1 ELSE 0 END','NOT {}']:
            yield 'expression',f'SELECT a FROM t WHERE {expr.format(name)}'
    for name in ['missing', 'k', 'unknown()', 'abs(1,2)', 't.missing']:
        for where in ['k=4', "missing'4'", "k'4'", 'k=4 ?1', 'k=4 AND', "k=4 AND missing'4'", 'k=']:
            yield 'precedence',f'SELECT {name} FROM t WHERE {where}'
    for query in ["SELECT missing'4'", "SELECT unknown?1","SELECT 'hello' 'alias'", "SELECT 12 'alias'",
                  "SELECT a z FROM t WHERE z='four'","SELECT a z FROM t WHERE z'four'",
                  "SELECT a AS x FROM t WHERE x?1","SELECT a FROM t WHERE missing$arg",
                  "SELECT k FROM t WHERE missing IN (SELECT k FROM t)","SELECT t.missing FROM t",
                  "SELECT a FROM t WHERE \"missing\"='four'", "SELECT k AS z FROM t ORDER BY z DESC",
                  "SELECT x.a FROM t x JOIN t y ON x.k=y.k WHERE k=4"]:
        yield 'control',query


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=3)
    args=parser.parse_args()
    programs=[p.resolve() for p in (args.sqlite3,args.bloodlite)]
    if programs[0].samefile(programs[1]):
        raise SystemExit('Choose independent executables.')
    total,fail=Counter(),Counter()
    for group,query in cases():
        if args.group and group not in args.group.split(','):
            continue
        sql=SETUP+'\n'+query+';\nSELECT count(*) FROM t;'
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            a,b=[execute(str(p),Path(folder),sql) for p,folder in zip(programs,[left,right])]
        total[group]+=1
        if a!=b or int(a['exit'])<0 or int(b['exit'])<0:
            fail[group]+=1
            if fail[group]<=args.examples:
                print('FAIL',group,query)
                for key in sorted(set(a)|set(b)):
                    if a.get(key)!=b.get(key):
                        print(key,repr(a.get(key,b'')[:190]),repr(b.get(key,b'')[:190]))
    if not total:
        raise SystemExit('No matching cases.')
    for group,n in total.items():
        print(f'{group} {n-fail[group]}/{n}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
