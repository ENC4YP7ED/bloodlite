"""Differential replay of packed numeric writes, width changes and fallback."""
from deferred_update import stdin, values, SCHEMA, STATE, SUM, REOPEN
import reopen_check


def histories():
    for width, n in [(512, 252), (1024, 1024), (4096, 8192), (65536, 256)]:
        create = f'PRAGMA page_size={width};' + SCHEMA
        seed = stdin(create + values(n))
        stop = min(2048, n)
        inc = f'UPDATE t SET points=points+1 WHERE k<={stop};'
        dec = f'UPDATE t SET points=points-1 WHERE k<={stop};'
        mixed = 'UPDATE t SET points=points+300 WHERE k>=6 AND k<=44;'
        for label, script in (
            ('grow', 'BEGIN;'+inc+'COMMIT;'+SUM),
            ('undo', 'BEGIN;'+inc+SUM+'ROLLBACK;'+SUM+STATE),
            ('release', 'SAVEPOINT s;'+inc+SUM+'RELEASE s;'+STATE),
            ('revert', 'BEGIN;'+inc+'SAVEPOINT s;'+dec+SUM+'ROLLBACK TO s;RELEASE s;COMMIT;'+SUM),
            ('shrink', dec+SUM+STATE),
            ('narrow', mixed+SUM),
            ('read', inc+'SELECT k,label FROM t WHERE k=17;'+SUM),
            ('duplicate', 'BEGIN;'+inc+'UPDATE t SET k=1 WHERE k=2;\nROLLBACK;'+SUM),
            ('insert', inc+f"INSERT INTO t VALUES({n+1}, 0, 0, 'next');"+SUM),
            ('delete', inc+'DELETE FROM t WHERE k<=17;'+SUM),
        ):
            yield f'{width}-{label}', [seed, stdin(script), stdin(REOPEN)]
    # Canonical signed tag boundaries, fields after the edited integer and
    # a payload-length varint crossing. Exercise both arithmetic directions.
    edges = [0,1,2,-1,None]
    for bits in (7,15,23,31,47):
        edges.extend([2**bits-1,2**bits,-2**bits,-2**bits-1])
    for label, xs in (
        ('edges', edges), ('null', [None]*5),
        ('large', [127, 128, -(2**63), 2**63-1]),
        ('text', [1, 2, 127, "'text'", "X'0001'"]),
        ('float', [0, 1, 127, '1.5']),
    ):
        for decl in ('',' STRICT') if label in ('edges','null','large') else ('',):
            seed = stdin('CREATE TABLE t(k INTEGER PRIMARY KEY,x INTEGER,y TEXT,z BLOB)'+decl+
                         ';INSERT INTO t VALUES '+
                         ','.join(f"({i},{x if x is not None else 'NULL'},'{'v'*(117+i%5)}',X'00FF')"
                                  for i,x in enumerate(xs,-5))+';')
            for op in ('+1','-1','+256','-128'):
                write = f'BEGIN;UPDATE t SET x=x{op} WHERE k>=-5;COMMIT;'
                read = 'SELECT k,typeof(x),quote(x),y,hex(z) FROM t ORDER BY k;PRAGMA integrity_check;'
                yield label+decl+op,[seed, stdin(write+STATE),stdin(read)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('numeric-update', histories(), 'numeric-update.json'))

