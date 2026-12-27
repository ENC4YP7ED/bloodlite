"""Exercise physical rowid movement, partial scans and transaction recovery.

Every step runs in a fresh process. The differential harness compares
streams, status, sidecars and raw images and rechecks file integrity.
"""
import compare
import reopen_check


def histories():
    for width, mode in ((512, 'OFF'), (1024, 'OFF'), (1024, 'FAST'), (4096, 'ON')):
        for index, predicate in (('amount DESC, label COLLATE NOCASE', 'active=1'),
                                 ('label COLLATE NOCASE, amount', 'active=0')):
            ddl = (f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; '
                   'CREATE TABLE queue(k INTEGER PRIMARY KEY, label TEXT, amount INT, active INT);')
            rows = ','.join(f"({k},'{'x'*(k%6+1)}',{(k*7)%11},{int(k%3==0)})" for k in range(-5,12))
            setup = (ddl + f'INSERT INTO queue VALUES {rows}; '
                     f'CREATE INDEX by_priority ON queue({index}) WHERE {predicate};')
            check = ('SELECT k,label,amount,active FROM queue ORDER BY k; '
                     'PRAGMA integrity_check;')
            actions = [
                ('delete', f'DELETE FROM queue WHERE {predicate};'),
                ('shift', f'UPDATE queue SET k=k+100 WHERE {predicate};'),
                ('negative', f'UPDATE queue SET k=k-100 WHERE {predicate};'),
                ('wide-key', f'UPDATE queue SET k=k+20000 WHERE {predicate};'),
                ('all', 'UPDATE queue SET k=k+100;'),
                ('move-rekey', f'UPDATE queue SET k=k+130,amount=9-amount WHERE {predicate};'),
                ('collision', f'UPDATE queue SET k=500 WHERE {predicate};'),
                ('empty', 'UPDATE queue SET k=k+30 WHERE k>700;'),
            ]
            for name, command in actions:
                for rollback in (False, True):
                    end = 'ROLLBACK TO p; RELEASE p; COMMIT;' if rollback else 'RELEASE p; COMMIT;'
                    sql = f'PRAGMA secure_delete={mode}; BEGIN; SAVEPOINT p; {command} {end}'
                    yield f'{width}-{mode}-{predicate}-{name}-{int(rollback)}', [
                        compare.Step(setup), compare.Step(sql), compare.Step(check),
                    ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('leaf-actions', histories(), 'leaf-actions.json'))
