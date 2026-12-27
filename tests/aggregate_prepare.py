"""Differential checks of prepared aggregate metadata and live data."""
import argparse, hashlib, json, os, subprocess, tempfile
from pathlib import Path

def cases():
    for n in (0, 16, 512):
        for op in ('count(*)', 'count(x)', 'sum(x)', 'min(x)', 'max(x)', 'min(id)', 'sum(id)', 'max(tag)'):
            yield n, '', f'SELECT {op} FROM t', 'INSERT INTO t VALUES(1001,99,\'z\')'
    for projection in (
        'sUm /*A*/ ( /*col*/ x )', 'COUNT([x])', 'max("x")', 'min(T.x)', 'sum(x) AS total',
        'COUNT(DISTINCT x)', 'SUM(x+1)', 'sum(x) FILTER(WHERE x<0)', 'COUNT(*)+1', 'count(1)',
        'count(x), min(x), max(x),sum(x)', 'sum(null)', 'COUNT(?)', 'SUM(rowid)', 'COUNT(nonexistent)',
        'SUM(*)', 'sum(x,x)', 'sum(sum(x))', 'min()', 'max(x,9)', 'sum(x COLLATE binary)',
    ):
        yield 16, '', f'SELECT {projection} FROM t; SELECT 1;', ''
    for q in (
        'SELECT count(*) FROM t WHERE x IS NULL', 'SELECT sum(x) FROM t GROUP BY tag',
        'SELECT sum(x) FROM t LIMIT 0', 'SELECT sum(x) FROM no_table',
        'SELECT SUM("x") FROM "t";', 'SELECT count(*) FROM main.t',
    ):
        yield 16, '', q, ''
    for change in (
        'BEGIN; DELETE FROM t; ROLLBACK', 'DELETE FROM t', 'UPDATE t SET x=NULL', 'UPDATE t SET x=0.5',
        'PRAGMA query_only=ON', 'PRAGMA full_column_names=ON; PRAGMA short_column_names=OFF',
        'PRAGMA reverse_unordered_selects=ON', 'ALTER TABLE t RENAME COLUMN x TO y',
        'DROP TABLE t; CREATE TABLE t(x INTEGER); INSERT INTO t VALUES(8),(12)',
        'CREATE TEMP TABLE t(x INTEGER); INSERT INTO temp.t VALUES(-4),(3)',
        'CREATE INDEX ix ON t(x)', 'UPDATE t SET x=9223372036854775807',
    ):
        yield 16, '', 'SELECT sum(x) FROM t', change
    for setup in ('PRAGMA query_only=ON', 'CREATE TEMP TABLE t(x INTEGER); INSERT INTO temp.t VALUES(17)',
                  'PRAGMA reverse_unordered_selects=ON', 'UPDATE t SET x=0.5', 'UPDATE t SET x=9223372036854775807'):
        yield 16, setup, 'SELECT sum(x) FROM t', ''

    # A direct scalar query must retain its exact result label, parameter
    # spans and SQL tail across reset, DML and a fresh schema resolution.
    for field in ('X', 'ID', 'tag'):
        for op in ('sUm', 'MiN', 'mAx', 'CoUnT'):
            for suffix in ('', '\n', '   ; SELECT 1;'):
                for after in ('UPDATE t SET x=NULL', 'INSERT INTO t VALUES(301,-7,\'b\')'):
                    yield 47, '', f'sElEcT\t{op} (\n{field}\t)\r\nFrOm T{suffix}', after
    for suffix in ('', '\n', '; SELECT ?1'):
        for op in ('count( * )', 'COUNT(*)', 'min(id)', 'SUM (x)'):
            yield 47, '', f'SELECT {op} FROM t{suffix}', 'ALTER TABLE t ADD COLUMN v REAL'
    for field in ('n_1', 'col$2', 'delta_ß'):
        rename='ALTER TABLE t RENAME COLUMN x TO '+field
        yield 47, rename, f'SELECT sum({field}) FROM t; SELECT 42', ''
    for expr in ('sum(x) AS s', 'sum (x+1)', 'max(t.x)', 'sum(NULL)', 'count( ? )', 'count(DISTINCT tag)'):
        yield 47, '', f'SELECT {expr} FROM t; SELECT 1', ''

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('headers','library','candidate','report'):
        parser.add_argument(name, type=Path)
    opt=parser.parse_args()
    client=Path(__file__).with_suffix('.c').resolve()
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for tag,h,lib in (('oracle', opt.headers, opt.library), ('test',opt.candidate,opt.candidate/'libbloodlite_compat.a')):
            subprocess.run([os.environ.get('CC','cc'),'-std=c11','-O2','-Wall','-Wextra','-Werror',
                            '-I'+str(h.resolve()),str(client),str(lib.resolve()),'-lpthread','-ldl','-lm','-o',str(base/tag)],check=True)
        for n,before,query,after in cases():
            streams=[]
            for tag in ('oracle','test'):
                with tempfile.TemporaryDirectory(dir=base) as wd:
                    r=subprocess.run([base/tag,str(n),before,query,after],cwd=wd,capture_output=True,timeout=15)
                    files={p.name:p.read_bytes() for p in Path(wd).iterdir()}
                    if r.returncode!=0 or r.stderr:
                        raise ValueError((n,before,query,after,tag,r.returncode,r.stderr[:140]))
                    if not {'before.db','after.db'}<=set(files) or files.get('prepared.db',files['before.db'])!=files['before.db']:
                        raise ValueError(('unexpected mutation',n,before,query,after,tag))
                    streams.append((r.stdout,r.stderr,r.returncode,files))
            left,right=streams
            if left!=right:
                print(len(results), n, before, query, after, 'images', left[3]==right[3])
                for a,b in zip(left[0].splitlines(),right[0].splitlines()):
                    if a!=b:
                        print('first output difference',a,b)
                        break
            results.append(dict(n=n,before=before,query=query,after=after,exact=left==right,
                   expected=[hashlib.sha256(data).hexdigest() for data in (left[0],*left[3].values())]))
    opt.report.write_text(json.dumps(results,indent=2)+'\n')
    passed=sum(row['exact'] for row in results)
    print(f"{passed}/{len(results)} exact aggregate preparation cases")
    return int(passed!=len(results))

if __name__=='__main__':
    raise SystemExit(main())
