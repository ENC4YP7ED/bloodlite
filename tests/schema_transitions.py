"""Restart between each partial-index edit, REINDEX, and catalog rewrite."""
import compare
import reopen_check


INDEX_EDITS = [
    ('activate', 'UPDATE items SET active=1;'),
    ('deactivate', 'UPDATE items SET active=0;'),
    ('toggle', 'UPDATE items SET active=1-active;'),
    ('decrease', 'UPDATE items SET active=0 WHERE id<0;'),
    ('all-sort', 'UPDATE items SET score=11-score;'),
    ('subset-sort', 'UPDATE items SET score=-score WHERE id%2=0;'),
    ('sort-enter', 'UPDATE items SET active=1, score=score+4;'),
    ('sort-leave', 'UPDATE items SET active=0,score=score+2 WHERE id<0;'),
    ('sort-toggle', 'UPDATE items SET active=1-active, score=-score;'),
    ('rename', "UPDATE items SET title=title||'-renamed' WHERE id<2;"),
    ('delete', 'DELETE FROM items WHERE id<3;'),
    ('delete-all', 'DELETE FROM items;'),
    ('expression', 'UPDATE items SET title=upper(title),score=score-3;'),
    ('multiply', 'UPDATE items SET score=score*2 WHERE score>2;'),
    ('append', "INSERT INTO items VALUES(14,'p',0,1),(13,'q',3,1),(11,'a',6,1),(10,'x',9,0);"),
]


def index_cases(width, mode):
    ddl = (f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; '
           'CREATE TABLE items(id INTEGER PRIMARY KEY, title TEXT NOT NULL, score INT, active INT); ')
    rows = ','.join(f"({k-4},'row-{k}',{(k*7)%11},{int(k%3!=0)})" for k in range(1,11))
    seed = 'INSERT INTO items VALUES ' + rows + ';'
    read = compare.Step('SELECT * FROM items ORDER BY id; PRAGMA integrity_check;')
    for direction in ('ASC', 'DESC'):
        indexes = [
            ('active', f'score {direction},title', 'active=1'),
            ('score', f'score {direction},title', 'score>3'),
            ('expression', f'lower(title) {direction}, score', 'active=1'),
        ]
        for kind, terms, predicate in indexes:
            setup = ddl + seed + f'CREATE INDEX visible ON items({terms}) WHERE {predicate};'
            for change, sql in INDEX_EDITS:
                yield f'{width}-{mode}-{kind}-{direction}-{change}', [
                    compare.Step(setup),
                    compare.Step(f'PRAGMA secure_delete={mode};BEGIN; {sql} COMMIT;'),
                    read,
                    compare.Step(f'PRAGMA secure_delete={mode};REINDEX visible;'),
                    read,
                ]


DEPENDENCIES = [
    ('view', 'CREATE VIEW visible AS SELECT id,title FROM items WHERE score>0;'),
    ('views', 'CREATE VIEW visible AS SELECT id,title FROM items WHERE score>0;'
              'CREATE VIEW high AS SELECT * FROM items WHERE score>2;'),
    ('trigger', 'CREATE TRIGGER send AFTER UPDATE OF title ON items BEGIN SELECT new.title; END;'),
    ('indexed', 'CREATE INDEX ix ON items(score, title) WHERE score>0;'
                'CREATE VIEW visible AS SELECT title FROM items;'),
    ('unrelated', 'CREATE VIEW visible AS SELECT 1;CREATE VIEW high AS SELECT 3;'),
]


DDL_EDITS = [
    ('cycle', ['RENAME COLUMN title TO topic', 'ADD COLUMN score2 INT DEFAULT 3',
               'RENAME COLUMN topic TO title']),
    ('add-last', ['RENAME COLUMN title TO t', 'RENAME COLUMN t TO subtitle', 'ADD COLUMN score2 INT']),
    ('drop', ['RENAME COLUMN title TO topic', 'ADD COLUMN x INT', 'DROP COLUMN x',
              'RENAME COLUMN topic TO label']),
    ('table', ['RENAME COLUMN title TO name', 'RENAME TO library']),
    ('table-first', ['RENAME TO library']),
    ('chain', ['RENAME COLUMN title TO t', 'RENAME COLUMN t TO secondary',
               'RENAME COLUMN secondary TO textvalue', 'RENAME COLUMN textvalue TO title']),
]


def schema_cases(width, mode):
    setup = (f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; '
             'CREATE TABLE items(id INTEGER PRIMARY KEY, title TEXT UNIQUE, score INT); '
             "INSERT INTO items VALUES(1,'one',51),(2,'two',52),(3,'three',53);")
    for obj, branches in DEPENDENCIES:
        for label, sequence in DDL_EDITS:
            steps = [compare.Step(setup + branches)]
            for op in sequence:
                steps.append(compare.Step(f'PRAGMA secure_delete={mode}; ALTER TABLE items {op};'))
            steps.append(compare.Step('SELECT rowid,* FROM sqlite_schema ORDER BY rowid; PRAGMA integrity_check;'))
            yield f'{width}-{mode}-{obj}-{label}', steps


def histories():
    for width, mode in ((512,'OFF'), (1024,'OFF'), (1024,'FAST'), (4096,'ON')):
        yield from index_cases(width, mode)
        yield from schema_cases(width, mode)


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-transitions', histories(), 'schema-transitions.json'))
