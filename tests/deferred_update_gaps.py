"""Separate diagnostic for existing post-UPDATE errors, ALTER, and trigger gaps.

Keep these families visible, including the matching cases for comparison. This
is a strict differential and returns nonzero for any mismatch.
"""
from deferred_update import SCHEMA, SUM, REOPEN, values, stdin
import reopen_check


def histories():
    for width,n in ((512,40),(1024,180),(4096,1000),(65536,70)):
        prefix = '' if width==4096 else f'PRAGMA page_size={width};'
        seed = stdin(prefix+SCHEMA+values(n))
        high = max(1,n//10)
        inc = f'UPDATE t SET points=points+1 WHERE k<={high};'
        yield f'{width}-late-missing', [seed,stdin(inc+'UPDATE t SET x=x+1 WHERE k=3;'),stdin(REOPEN)]
        yield f'{width}-reopen-ddl', [seed,stdin('BEGIN;'+inc+'ALTER TABLE t RENAME COLUMN label TO memo;ALTER TABLE t RENAME COLUMN memo TO label;COMMIT;'+SUM),stdin(REOPEN)]
    for label, extra in (('primary',' WITHOUT ROWID'),('strict',' STRICT'),('normal','')):
        trigger='CREATE TRIGGER tr AFTER UPDATE ON t BEGIN UPDATE t SET bucket=11 WHERE k=NEW.k; END;'
        seed=stdin(SCHEMA[:-1]+extra+';'+values(42)+trigger)
        yield label+'-trigger',[seed,stdin('BEGIN;UPDATE t SET points=points-1 WHERE k>25;COMMIT;'+SUM),stdin(REOPEN)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('deferred-update-gaps',histories(),'deferred-update-gaps.json'))
