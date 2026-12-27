"""Cross-process differentials for rowid-indexed UPDATE and subsequent reads."""
from compare import Step
import reopen_check


SCHEMA = 'CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);'
SUM = 'SELECT sum(points) FROM t;'
AGGS = 'SELECT count(*),sum(points),min(k),max(k),sum(bucket) FROM t;'
STATE = 'SELECT changes(),total_changes(),last_insert_rowid();'
REOPEN = AGGS+'SELECT k,bucket,points,label FROM t ORDER BY k;PRAGMA integrity_check;'


def stdin(sql, *flags):
    return Step(sql+'\n', flags=flags, stdin=True)


def values(n):
    rows = (f"({k},{k%20},{k*37%1009},'item-{k:06d}')" for k in range(1,n+1))
    return 'INSERT INTO t VALUES '+','.join(rows)+';'


def scripts(n):
    high = max(1,n//10)
    inc = f'UPDATE t SET points=points+1 WHERE k<={high};'
    down = f'UPDATE t SET points=points-1 WHERE k>={n-high};'
    miss = 'UPDATE t SET points=points+1 WHERE k=-1;'
    delete = f'DELETE FROM t WHERE k={n//2};'
    duplicate = 'UPDATE t SET k=2 WHERE k=1;'
    yield 'commit', stdin('BEGIN;'+inc+'COMMIT;'+SUM)
    yield 'autocommit', stdin(inc+AGGS+STATE)
    yield 'implicit-close', stdin('BEGIN IMMEDIATE;'+inc+SUM)
    yield 'rollback', stdin('BEGIN;'+inc+AGGS+'ROLLBACK;'+SUM+STATE)
    yield 'savepoint', stdin('BEGIN;'+inc+'SAVEPOINT p;'+down+SUM+'ROLLBACK TO p;'+inc+SUM+'RELEASE p;COMMIT;'+STATE)
    yield 'outer-savepoint', stdin('SAVEPOINT s;'+inc+AGGS+'ROLLBACK TO s;RELEASE s;'+SUM)
    yield 'double', stdin('BEGIN;'+inc+SUM+down+SUM+inc+'END;'+STATE)
    yield 'undo', stdin(inc+'BEGIN;'+down+'ROLLBACK;'+AGGS+inc+SUM)
    yield 'noop', stdin('UPDATE t SET points=points WHERE k>=2;'+AGGS+STATE)
    yield 'miss', stdin(miss+SUM+STATE)
    yield 'mixed', stdin('BEGIN;'+inc+delete+AGGS+'ROLLBACK;'+AGGS)
    yield 'mixed-before', stdin('BEGIN;'+delete+inc+SUM+'COMMIT;'+AGGS)
    yield 'suffix', stdin(down+'SELECT sum(points) AS total FROM main.t;','-json')
    yield 'print', stdin(inc+'SELECT min(points),max(points),sum(points),count(*) FROM t;','-header','-csv')
    yield 'read-write-read', stdin(inc+'SELECT label FROM t WHERE k=1;'+down+SUM)
    yield 'after-error', stdin(inc+duplicate+'\n'+SUM+STATE)
    yield 'before-error', stdin('BEGIN;'+inc+duplicate+'\nROLLBACK;'+SUM+STATE)
    yield 'too-wide', stdin("UPDATE t SET label=label||'x' WHERE k=5;"+AGGS)
    yield 'narrow', stdin("UPDATE t SET label='short' WHERE k=4;"+down+SUM)
    yield 'null', stdin('UPDATE t SET points=NULL WHERE k=4;'+AGGS)
    yield 'tuple', stdin('UPDATE t SET (points,bucket)=(points+1,bucket-1) WHERE k=9;'+AGGS)
    yield 'json-null', stdin("UPDATE t SET points=0 WHERE k=4;SELECT sum(points),count(points) FROM t;",'-json')
    yield 'expression', stdin('UPDATE t SET points=abs(points)+1 WHERE k=3;'+SUM)
    yield 'read-only', stdin(inc,'-readonly')
    yield 'query-only', stdin('BEGIN;PRAGMA query_only=ON;'+inc)
    yield 'abort', stdin('BEGIN;'+inc+duplicate+'\nCOMMIT;','-bail')
    yield 'non-key', stdin('UPDATE t SET points=points+1 WHERE bucket=1;'+AGGS)
    yield 'returning', stdin('UPDATE t SET points=points+1 WHERE k=2 RETURNING points;'+SUM)


def histories():
    for width,n in ((512,40),(1024,180),(4096,1000),(65536,70)):
        # The default 4096-byte case is exactly the CLI update seed and SQL.
        prefix = '' if width==4096 else f'PRAGMA page_size={width};'
        seed = stdin(prefix+SCHEMA+values(n))
        for label, script in scripts(n):
            yield f'{width}-{label}', [seed, script, stdin(REOPEN)]
    for label, extra in (
        ('primary',' WITHOUT ROWID'),('strict',' STRICT'),('normal',''),
    ):
        for tag, tail in (
            ('index','CREATE INDEX ix ON t(points);'),
            ('plain',''),
        ):
            seed=stdin(SCHEMA[:-1]+extra+';'+values(42)+tail)
            yield label+'-'+tag,[seed,stdin('BEGIN;UPDATE t SET points=points-1 WHERE k>25;COMMIT;'+SUM),stdin(REOPEN)]
    for name, points in (
        ('signed', '-32769,-32768,-129,-128,-1,0,1,2,127,128,255,256,32767,32768,8388608'),
        ('mixed', "2,3.5,NULL,7,'alpha',X'00FF',-1"),
        ('large', '9223372036854775807,15,-8'),
    ):
        vals=','.join(f"({k},1,{v},'x')" for k,v in enumerate(points.split(','),1))
        seed=stdin(SCHEMA+'INSERT INTO t VALUES '+vals+';')
        yield name,[seed,stdin('BEGIN;UPDATE t SET points=points+1 WHERE k>=1;COMMIT;'+SUM),
                    stdin('SELECT k,typeof(points),quote(points) FROM t ORDER BY k;PRAGMA integrity_check;')]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('deferred-update',histories(),'deferred-update.json'))
