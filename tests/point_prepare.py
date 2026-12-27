"""Differential checks of prepared point metadata, parameter slots and live data."""
import argparse, hashlib, json, os, subprocess, tempfile
from pathlib import Path

def cases():
    for n in (0,16,512):
        for projection in ('id', 'x', 'tag', 'X', '[x]', '"x"', 'rowid', 'x, tag', 't.x', 'x AS name', 'null', "'x'","x+1"):
            yield n, '', f'SELECT {projection} FROM t WHERE id=?1', ''
    for op in ('=', '==', 'IS'):
        for slot in ('?', '?1', '?3', ':key', '@ID', '$k'):
            yield 16, '', f'SELECT /* field */ x FROM [t] WHERE "ID"{op} {slot}; SELECT 1;', ''
    for pred in ('rowid=?', '[id]=?', '"id"=?', 'x=?', 't.id=?1', '?1=id', 'missing=?', 'id=?1 LIMIT 0', "'id'=?1"):
        yield 16, '', f'SELECT x FROM t WHERE {pred}', ''
    for q in ('SELECT X FROM t WHERE id=?', 'SELECT tag FROM t WHERE id=?'):
        for setting in ('PRAGMA query_only=ON','PRAGMA reverse_unordered_selects=ON',
                        'PRAGMA full_column_names=ON;PRAGMA short_column_names=OFF',
                        'PRAGMA short_column_names=OFF','CREATE INDEX ix ON t(x)'):
            yield 16, setting, q, ''
    for change in (
        'BEGIN; DELETE FROM t; ROLLBACK', 'DELETE FROM t', 'UPDATE t SET x=NULL', 'UPDATE t SET x=0.5',
        'PRAGMA query_only=ON', 'PRAGMA full_column_names=ON; PRAGMA short_column_names=OFF',
        'PRAGMA reverse_unordered_selects=ON', 'ALTER TABLE t RENAME COLUMN x TO y',
        'DROP TABLE t; CREATE TABLE t(x INTEGER,id INTEGER PRIMARY KEY); INSERT INTO t VALUES(8,2)',
        'CREATE TEMP TABLE t(x INTEGER,id INTEGER PRIMARY KEY); INSERT INTO temp.t VALUES(-4,2)',
        'CREATE INDEX ix ON t(x)', 'UPDATE t SET x=9223372036854775807',
    ):
        yield 16, '', 'SELECT x FROM t WHERE id=?1', change
    for q in ('SELECT missing FROM t WHERE id=?','SELECT x FROM nowhere WHERE id=?'):
        yield 16, '', q, ''

    # A bare field and key remain case-insensitive. Exercise real byte
    # spans through expansion, sparse parameter slots and statement tails.
    for field in ('id', 'X', 'tag'):
        for op in ('=', '==', 'iS'):
            for slot in ('?', '?1', '?3', '?001'):
                for suffix in ('', '\n', ' ; SELECT 42;'):
                    yield 16, '', f'sElEcT\t{field}\nFrOm T wHeRe\r\nId {op} {slot}{suffix}', ''
    for field in ('Value_42', 'x$1', 'delta_ß'):
        rename = 'ALTER TABLE t RENAME COLUMN x TO ' + field
        yield 16, rename, f'SELECT {field} FROM t WHERE id=?1', ''
    for slot in ('?', '?1', '?03'):
        query = f'SELECT x FROM t WHERE id={slot}'
        for change in (
            'ALTER TABLE t ADD COLUMN v TEXT',
            'DROP TABLE t; CREATE TABLE t(x TEXT,id INTEGER PRIMARY KEY); INSERT INTO t VALUES(11,2)',
            'CREATE TEMP TABLE t(x,id INTEGER PRIMARY KEY); INSERT INTO temp.t VALUES(NULL,2)',
            'DELETE FROM t WHERE id=2',
            'BEGIN; UPDATE t SET x=67 WHERE id=2; ROLLBACK',
        ):
            yield 16, '', query, change
    # Near misses go through the ordinary parser and retain its diagnostics.
    for query in (
        'SELECT x FROM t WHERE id = ?1 ORDER BY x',
        'SELECT x FROM t WHERE id IN (?1)', 'SELECT x FROM main.t WHERE id=?',
        'SELECT x FROM t WHERE id=?1 OR id=?1',
        'SELECT x FROM t WHERE id=? AND x IS NOT NULL',
        'SELECT x FROM t WHERE id=:key', 'SELECT x FROM t WHERE id=$key',
        'SELECT x FROM t WHERE id=?1 /* ? */; SELECT 1',
        'SELECT x FROM t WHERE id=?0', 'SELECT x FROM t WHERE id=?32767',
        'SELECT no_such_field FROM t WHERE id=?1',
        'SELECT x FROM t WHERE wrong_key=?',
        'SELECT x FROM missing_table WHERE id=?1',
    ):
        yield 16, '', query, ''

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
    print(f"{passed}/{len(results)} exact point preparation cases")
    return int(passed!=len(results))

if __name__=='__main__':
    raise SystemExit(main())
