#!/usr/bin/env python3
"""Compare independent CLI streams and files after reopening the same database."""
import argparse
from collections import Counter
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def seed(n):
    rows = ','.join(f"({k},{k%20},{k*37%1009},'item-{k:06d}')" for k in range(1, n+1))
    return 'CREATE TABLE t(k INTEGER PRIMARY KEY,bucket INTEGER,points INTEGER,label TEXT);INSERT INTO t VALUES '+rows+';'


def cases():
    yield 'reopen', seed(10000), ['SELECT bucket,count(*),sum(points) FROM t GROUP BY bucket ORDER BY bucket']
    yield 'reopen', seed(1000), ['SELECT count(*),sum(a.points+b.points) FROM t a JOIN t b ON b.k=a.k WHERE a.k>50']
    rows = ','.join(f"({k},{k%17-8},{k*97%139-69},{'NULL' if k%4==0 else k},'t-{k}')" for k in range(-73, 162))
    data = f'CREATE TABLE x(id INTEGER PRIMARY KEY,g INTEGER,v INTEGER,w INTEGER,n TEXT);INSERT INTO x VALUES {rows};'
    group = []
    for where in ['', ' WHERE id>0', ' WHERE g>=3', ' WHERE g<0', ' WHERE v<>12', ' WHERE id<=-1',
                  ' WHERE id=2', ' WHERE w=1', ' WHERE w IS NULL', ' WHERE 0']:
        for order in ['', ' ORDER BY 1 DESC LIMIT 7 OFFSET 2', ' ORDER BY 3,1']:
            group.append(f'SELECT g,count(*),sum(v),sum(w),min(id),max(w),count(w),sum(v+w) FROM x{where} GROUP BY g{order}')
    group += [
        'SELECT a.g AS grp, count(*) AS n FROM main.x AS a GROUP BY grp HAVING n>=4 ORDER BY n,grp',
        'SELECT g,count(distinct v),sum(v) FILTER (WHERE w>3),count(w) FROM x GROUP BY 1 ORDER BY 1',
        'SELECT x.g,count(*),avg(x.v),total(w) FROM x GROUP BY x.g ORDER BY 1',
        'SELECT g,sum(v+v),count(v+w),min(v+w),max(v+w) FROM x GROUP BY g HAVING sum(v) IS NOT NULL',
        'SELECT g,w%4,count(*) FROM x GROUP BY g,w%4 ORDER BY 1,2',
        'SELECT g,group_concat(n ORDER BY id) FROM x GROUP BY 1 ORDER BY 1',
        'SELECT g,n,min(id) FROM x GROUP BY 1 ORDER BY 1',
        'SELECT g,n,max(id) FROM x GROUP BY 1 ORDER BY 1',
        'SELECT DISTINCT count(*) FROM x GROUP BY g ORDER BY 1',
        'SELECT g,sum(w) FROM x WHERE id IN (2,3,7) GROUP BY g ORDER BY g',
        'SELECT g,count(*) FROM x GROUP BY g LIMIT 0',
        'SELECT g, count(*),row_number() OVER (ORDER BY g) FROM x GROUP BY g ORDER BY g',
    ]
    yield 'integer-group', data, group
    yield 'indexed-group', data+'CREATE INDEX by_g ON x(g,id);', group
    mixed = ("CREATE TABLE mix(k,v,w);"
             "INSERT INTO mix VALUES (NULL,8,2),(1,4,0),(1.0,12,2),('1',3,NULL),"
             "('A','2',-3),('a','1','5'),(X'00',NULL,4),(NULL,'3',2),"
             "(-9223372036854775808,2,2),(9223372036854775807,0.5,-4),('🌗',-4,2);")
    yield 'mixed', mixed, [
        f'SELECT {key},{agg} FROM mix GROUP BY {key} ORDER BY 1'
        for key in ['k','k COLLATE NOCASE','typeof(k)','v','w']
        for agg in ['count(*),count(v),sum(v),sum(v+w)', 'total(v),sum(w),max(w),min(v)', 'count(distinct v)']
    ]
    yield 'nonfinite', 'CREATE TABLE f(g,x,y);INSERT INTO f VALUES(1,1e999,-1e999),(1,3,4);', [
        'SELECT g,count(x+y),sum(x+y),min(x+y),max(x+y) FROM f GROUP BY g']
    for expr in ['9223372036854775807,1', '-9223372036854775808,-1']:
        a,b = expr.split(',')
        ddl = f'CREATE TABLE big(k,v,w);INSERT INTO big VALUES(1,{a},{b}),(1,{b},1);'
        yield 'overflow', ddl, ['SELECT k,sum(v) FROM big GROUP BY k', 'SELECT k,sum(v+w) FROM big GROUP BY k']
    more = data + ("CREATE TABLE y(id INTEGER PRIMARY KEY,p INTEGER);"
                   "INSERT INTO y VALUES(-500,2),(-73,3),(-20,17),(0,NULL),(53,7),(88,0),(161,-5),(450,16);")
    join = []
    for style in ['JOIN', 'LEFT JOIN', 'INNER JOIN']:
        for on in ['ON a.id=b.id','ON b.id==a.id','USING(id)','ON a.rowid=b.rowid',
                   'ON a.id=b.id AND b.p>0','ON a.id=b.id+1']:
            for where in ['', ' WHERE a.id>0']:
                join.append(f'SELECT count(*),sum(a.v+b.p),count(b.p),min(a.id),max(b.id) FROM x a {style} y b {on}{where}')
    join += [
        'SELECT a.rowid,a.n,b.id,b.p FROM x a JOIN y b ON a.id=b.id ORDER BY 1',
        'SELECT a.rowid,a.n,b.rowid,b.p FROM x a LEFT JOIN y b ON a.id=b.id ORDER BY 1',
        'SELECT a.id,b.id FROM y a JOIN x b ON a.id=b.id ORDER BY 1',
        'SELECT a.g,count(*),sum(a.v+b.p) FROM x a JOIN y b ON b.id=a.id GROUP BY 1 ORDER BY 1',
        'SELECT count(*),sum(a.w+b.v) FROM x a JOIN x b ON b.id=a.id WHERE a.id<>3',
        'SELECT count(*),sum(a.w+b.p) FROM x a JOIN y b ON b.id=a.g WHERE a.id>4',
        'SELECT count(*),sum(a.w+b.p) FROM x a JOIN y b ON b.p=a.g WHERE b.id>4',
        'SELECT count(*),sum(a.w+b.v) FROM x a JOIN x b ON a.g=b.g WHERE a.id>25',
        'SELECT count(*),sum(a.w+b.v) FROM x a JOIN x b ON a.w=b.w',
        'SELECT count(*),sum(a.w+b.p) FROM x a LEFT JOIN y b ON b.p=a.v WHERE a.id>4',
        'SELECT count(*),sum(a.w+b.p) FROM x a RIGHT JOIN y b ON a.id=b.id',
        'SELECT count(*),sum(a.w+b.p) FROM x a FULL JOIN y b ON a.id=b.id',
    ]
    yield 'join', more, join
    yield 'empty', 'CREATE TABLE x(id INTEGER PRIMARY KEY,g INTEGER,v INTEGER,w INTEGER,n TEXT);CREATE TABLE y(id INTEGER PRIMARY KEY,p INTEGER);', join


def run(program, root, sql):
    proc = subprocess.run([program, 'case.db'], input=sql.encode(), capture_output=True, timeout=15, cwd=root)
    files = {f.name:f.read_bytes() for f in root.iterdir() if f.is_file()}
    return proc.returncode, proc.stdout, proc.stderr, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3', type=Path)
    parser.add_argument('bloodlite', type=Path)
    args = parser.parse_args()
    programs = args.sqlite3.resolve(), args.bloodlite.resolve()
    if programs[0].samefile(programs[1]):
        raise SystemExit('Choose independent executables.')
    os.environ.update(LC_ALL='C', TZ='UTC')
    total, bad = Counter(), Counter()
    for name, ddl, queries in cases():
        with TemporaryDirectory() as left, TemporaryDirectory() as right:
            paths = [Path(left),Path(right)]
            code, out, err, files = run(programs[0], paths[0], ddl+'\n')
            if (code,out,err)!=(0,b'',b'') or set(files)!={'case.db'}:
                raise RuntimeError((code, out, err))
            (paths[1]/'case.db').write_bytes(files['case.db'])
            for query in queries:
                prefix = '' if name=='reopen' else '.mode quote\n.headers on\n'
                ref, test = [run(exe,root,prefix+query+';\n') for exe,root in zip(programs,paths)]
                total[name] += 1
                if ref!=test or ref[3]!=files or min(ref[0],test[0])<0:
                    bad[name] += 1
                    if bad[name]<=4:
                        print('FAIL',name,query,repr(ref[:3])[:150],repr(test[:3])[:150],
                              'database' if ref[3]!=test[3] else '')
    for name,n in total.items():
        print(f'{name} {n-bad[name]}/{n}')
    print(f'{total.total()-bad.total()} passed, {bad.total()} failed')
    return int(bool(bad.total()))


if __name__=='__main__':
    raise SystemExit(main())
