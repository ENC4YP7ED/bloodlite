"""Opt-in differential diagnostics for signed rowids and a partial index.

Keeps reproducible open cases visible. The driver reports a nonzero exit
while any database image, stream, status or integrity result differs.
"""
import random
import compare
import reopen_check


OPERATIONS = [
    ('activate', 'UPDATE tasks SET done=1;'),
    ('deactivate', 'UPDATE tasks SET done=0;'),
    ('delete-indexed', 'DELETE FROM tasks WHERE done=1;'),
    ('delete-score', 'DELETE FROM tasks WHERE priority>3;'),
    ('toggle', 'UPDATE tasks SET done=1-done WHERE id<=10;'),
    ('reverse', 'UPDATE tasks SET priority=9-priority WHERE id>=-2;'),
    ('enter', 'UPDATE tasks SET priority=priority+1,done=1 WHERE id<10;'),
    ('move-rowid', 'UPDATE tasks SET id=id+100 WHERE done=1;'),
    ('uppercase', 'UPDATE tasks SET title=upper(title),done=1;'),
    ('add-members', 'UPDATE tasks SET done=1 WHERE done=0;'),
    ('flip-sort', 'UPDATE tasks SET done=1-done,priority=priority-3;'),
    ('delete-subset', 'DELETE FROM tasks WHERE id>=-2 AND id%2=1;'),
]


def histories():
    for seed in range(10):
        mode = ('OFF', 'FAST', 'ON')[seed % 3]
        rng = random.Random(seed*77+93)
        rows = []
        for i in range(-4, 12):
            title = 'x' * rng.randrange(1,8)
            rows.append(f"({i},'{title}',{rng.randrange(0,8)},{rng.randrange(0,2)})")
        ddl = (f'PRAGMA page_size=1024; PRAGMA secure_delete={mode}; '
               'CREATE TABLE tasks(id INTEGER PRIMARY KEY, title TEXT, priority INTEGER, done INTEGER);')
        setup = (ddl + 'INSERT INTO tasks VALUES ' + ','.join(rows) + '; '
                 'CREATE INDEX pending ON tasks(priority DESC, title COLLATE NOCASE) WHERE done=1;')
        for label, sql in OPERATIONS:
            yield f'{seed}-{mode}-{label}', [
                compare.Step(setup + ' BEGIN; ' + sql + ' COMMIT; PRAGMA integrity_check;'),
                compare.Step('SELECT id,title,priority,done FROM tasks ORDER BY id; PRAGMA integrity_check;'),
            ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('partial-followup',histories(),'partial-followup.json'))
