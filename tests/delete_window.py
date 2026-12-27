"""Left and right edge sibling windows, including exact bytes after restart."""
from deferred_update import SCHEMA, STATE, SUM, REOPEN, values, stdin
import reopen_check


def histories():
    for width,n,cuts in (
        (512,43,(14,15,17,19)), (512,82,(14,15,16,19)), (512,252,(14,15,17,22)),
        (1024,180,(29,30,31,34)), (1024,529,(29,30,31,34)),
        (4096,950,(117,119,122,126)),
    ):
        seed = stdin(f'PRAGMA page_size={width};'+SCHEMA+values(n))
        for cut in cuts:
            delete = f'DELETE FROM t WHERE k<={cut};'
            update = f'UPDATE t SET points=points+1 WHERE k<={min(n,252)};'
            for label, script in (
                ('prefix', delete+STATE+SUM),
                ('after-update', update+delete+SUM),
                ('savepoint', 'BEGIN;SAVEPOINT d;'+delete+SUM+'ROLLBACK TO d;RELEASE d;COMMIT;'+SUM),
                ('commit', 'BEGIN;'+delete+SUM+'COMMIT;'+STATE),
                ('suffix', f'DELETE FROM t WHERE k>{n-cut};'+SUM),
            ):
                yield f'{width}-{n}-{cut}-{label}', [seed, stdin(script), stdin(REOPEN)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('delete-window', histories(), 'delete-window.json'))

