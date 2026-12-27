"""Guard implicit result aliases, joins and post-FROM column lists on rename."""
import compare
import reopen_check
from schema_binding import BASE, RENAME, TOUCH


def histories():
    for width, vacuum, secure in (
        (4096,'NONE','OFF'), (512,'NONE','OFF'), (512,'NONE','ON'),
        (512,'FULL','FAST'), (1024,'INCREMENTAL','OFF'), (4096,'FULL','ON'),
    ):
        for label, select in (
            ('ordered', 'SELECT id,score FROM item ORDER BY id,score'),
            ('computed', 'SELECT id,score+1 score FROM item'),
            ('grouped', 'SELECT id,score FROM item GROUP BY id,score'),
            ('comma', 'SELECT i.id,i.score,a.score AS prior FROM item i,audit a WHERE i.id=a.id'),
            ('self', 'SELECT i.id,i.score,j.score AS prior FROM item AS i JOIN item AS j ON i.id=j.id'),
        ):
            setup=f'PRAGMA page_size={width}; PRAGMA auto_vacuum={vacuum};'+BASE+'CREATE VIEW report AS '+select+';'
            inspect=('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name;'
                     'SELECT * FROM item ORDER BY id; SELECT * FROM audit ORDER BY id;'
                     'SELECT * FROM report ORDER BY id; PRAGMA integrity_check;')
            yield f'{width}-{vacuum}-{secure}-{label}', [
                compare.Step(f'PRAGMA secure_delete={secure};'+q) for q in (setup,RENAME,inspect,TOUCH,inspect)
            ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-aliases', histories(), 'schema-aliases.json'))
