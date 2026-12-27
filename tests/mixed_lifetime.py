"""Reopen after staged multi-leaf writes, failed statements and savepoint rollback."""
import random
import compare
import reopen_check


def histories():
    for width in (512, 1024, 4096):
        for mode in ('OFF', 'FAST', 'ON'):
            setup = (f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; '
                     'CREATE TABLE entries(k INTEGER PRIMARY KEY, title TEXT NOT NULL, seq INT);')
            verify = ('PRAGMA integrity_check; SELECT count(*),sum(seq),min(k),max(k) FROM entries; '
                      'SELECT k,title,seq FROM entries ORDER BY k;')
            for n in (73, 281):
                keys = list(range(1, n + 1))
                random.Random(7391 + n).shuffle(keys)
                for name in ('shuffle', 'interleaved', 'late-duplicate', 'savepoint', 'wide'):
                    order = keys.copy()
                    if name == 'interleaved':
                        order = list(range(2, n*2+1, 2)) + list(range(1, n*2, 2))
                    if name == 'late-duplicate':
                        order += [order[4], -4]
                    if name == 'wide':
                        order = [3000, 1000] + keys
                    cells = []
                    for i,k in enumerate(order):
                        label = 'a' * (72 if name == 'wide' and i == 1 else 2 + k%13)
                        key = 'NULL' if i == n//2 and name == 'shuffle' else str(k)
                        cells.append(f"({key},'{label}',{i})")
                    batch = "INSERT INTO entries VALUES " + ','.join(cells) + ';'
                    if name == 'savepoint':
                        batch = 'SAVEPOINT s; ' + batch + ' ROLLBACK TO s; RELEASE s;'
                    run = (f'PRAGMA secure_delete={mode}; BEGIN; ' + batch +
                           ' COMMIT; SELECT changes(),total_changes(),last_insert_rowid();')
                    yield f'{width}-{mode}-{n}-{name}',[compare.Step(setup), compare.Step(run), compare.Step(verify)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('mixed-lifetime', histories(), 'mixed-lifetime.json'))
