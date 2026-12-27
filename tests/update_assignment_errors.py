"""Check resolution order and byte offsets for UPDATE and UPSERT assignments."""
from compare import Step
import reopen_check


SCHEMA = 'CREATE TABLE t(k INTEGER PRIMARY KEY,x INT, y INT GENERATED ALWAYS AS (x+1));'
SEED = Step(SCHEMA + 'INSERT INTO t(k,x) VALUES(1,10),(2,20),(3,30);')
REOPEN = Step('SELECT k,x,y FROM t ORDER BY k; PRAGMA integrity_check;')


def histories():
    for label, assignment in (
        ('missing-target', 'z=1'),
        ('same-name', 'z=z+1 WHERE k=3'),
        ('different-name', 'z=q+1 WHERE k=3'),
        ('function', 'z=abs(w)'),
        ('qualified', 'z=t.w'),
        ('quoted', '[bad name]=[bad name]+1'),
        ('later-set', 'x=10, z=q'),
        ('earlier-target', 'z=1, x=q'),
        ('earlier-rhs', 'x=q, z=2'),
        ('where', 'z=0 WHERE q'),
        ('generated', 'y=1'),
        ('generated-rhs', 'y=q'),
        ('valid', 'x=x+1 WHERE k=2'),
        ('tuple', '(z,x)=(q,0)'),
        ('missing-expression', 'z='),
        ('missing-equals', 'z'),
    ):
        query = 'UPDATE t SET ' + assignment + ';'
        yield label, [SEED, Step(query), REOPEN]
        yield 'stdin-' + label, [SEED, Step(query+'\n', stdin=True), REOPEN]
    for label, prefix, suffix in (
        ('autocommit', '', ''),
        ('rollback', 'BEGIN;', 'ROLLBACK;'),
        ('commit', 'BEGIN;', 'COMMIT;'),
        ('savepoint', 'SAVEPOINT s;', 'ROLLBACK TO s; RELEASE s;'),
    ):
        script = (prefix+'UPDATE t SET x=x+1 WHERE k<=2;UPDATE t SET z=z+1 WHERE k=3;\n'
                  +suffix+'SELECT changes(),total_changes(),last_insert_rowid() FROM t LIMIT 1;\n')
        yield label, [SEED, Step(script, stdin=True), REOPEN]
    for label, assignment in (
        ('target','z=excluded.x'),
        ('rhs','z=excluded.z'),
        ('both','z=w'),
        ('valid','x=excluded.x'),
    ):
        sql = 'INSERT INTO t(k,x) VALUES(3,10) ON CONFLICT(k) DO UPDATE SET '+assignment+';'
        yield 'upsert-'+label, [SEED, Step(sql), REOPEN]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('update-assignment-errors', histories(),
                                       'update-assignment-errors.json'))
