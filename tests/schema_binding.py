"""Cross-table trigger and view bindings across schema rewrites and restarts."""
import compare
import reopen_check


BASE = ("CREATE TABLE item(id INTEGER PRIMARY KEY,score INT,note TEXT);"
        "CREATE TABLE audit(id INTEGER PRIMARY KEY,score INT,note TEXT);"
        "INSERT INTO item VALUES(1,7,'base'),(2,9,'score');"
        "INSERT INTO audit VALUES(1,57,'old'),(2,39,'score');")
RENAME = 'ALTER TABLE item RENAME COLUMN score TO rating;'
TOUCH = 'UPDATE item SET rating=rating+4 WHERE id=1;'
MIRROR = 'CREATE TRIGGER mirror AFTER UPDATE OF score ON item WHEN NEW.score<>OLD.score BEGIN '


def plans():
    for label, body in (
        ('assign', 'UPDATE audit SET score=NEW.score WHERE id=NEW.id;'),
        ('source', 'UPDATE audit SET score=score+NEW.score WHERE id=OLD.id;'),
        ('control', "UPDATE audit SET note='score' WHERE id=NEW.id;"),
        ('filter', "UPDATE audit SET note='changed' WHERE score>=OLD.score;"),
        ('remove', 'DELETE FROM audit WHERE score>NEW.score AND id=OLD.id;'),
        ('nested', 'UPDATE audit SET score=(SELECT score FROM item WHERE id=NEW.id) WHERE id=NEW.id;'),
        ('append', "INSERT INTO audit(id,score,note) VALUES(NEW.id+10,NEW.score,'score');"),
        ('upsert', "INSERT INTO audit(id,score,note) VALUES(NEW.id,NEW.score,'score') "
                   "ON CONFLICT(id) DO UPDATE SET score=excluded.score+1;"),
        ('two', "UPDATE audit SET score=NEW.score WHERE id=NEW.id; UPDATE item SET note='score' WHERE id=NEW.id;"),
    ):
        yield label, MIRROR+body+' END;', RENAME, TOUCH, '', 'item'
    for label, select in (
        ('output', 'SELECT id,score AS score FROM item'),
        ('implicit', 'SELECT id,score score FROM item'),
        ('qualified', 'SELECT item.id,item.score,audit.score AS prior FROM item JOIN audit ON item.id=audit.id'),
        ('aliases', 'SELECT i.id,i.score,a.score AS prior FROM item AS i JOIN audit AS a ON i.id=a.id'),
        ('reverse', 'SELECT i.id,i.score,a.score AS prior FROM audit a JOIN item i ON i.id=a.id'),
        ('derived', 'SELECT id,score,(SELECT score FROM audit WHERE id=1) AS prior FROM item'),
    ):
        yield label, 'CREATE VIEW report AS '+select+';', RENAME, TOUCH, 'SELECT * FROM report ORDER BY id;', 'item'
    board='CREATE VIEW report(id,score) AS SELECT id,score FROM item;'
    view_trigger='CREATE TRIGGER edit INSTEAD OF UPDATE OF score ON report BEGIN '
    for label,action in (('direct','UPDATE item SET score=NEW.score WHERE id=OLD.id;'),
                         ('policy','UPDATE OR ABORT item SET score=NEW.score WHERE id=OLD.id;')):
        yield label, board+view_trigger+action+' END;', 'ALTER TABLE item RENAME TO fresh;', (
            'UPDATE report SET score=score+1 WHERE id=1;'), 'SELECT * FROM report ORDER BY id;', 'fresh'
    chain=board+'CREATE VIEW next_view AS SELECT id,score FROM report;'
    yield 'cascade', chain, RENAME, TOUCH, 'SELECT * FROM next_view ORDER BY id;', 'item'
    yield 'rollback', chain, 'SAVEPOINT s;'+RENAME+TOUCH+'ROLLBACK TO s; RELEASE s;', (
        'UPDATE item SET score=score+1 WHERE id=1;'), 'SELECT * FROM next_view ORDER BY id;', 'item'
    yield 'add-drop', board, RENAME+'ALTER TABLE item DROP COLUMN note;', TOUCH, (
        'SELECT * FROM report ORDER BY id;'), 'item'


def histories():
    for width, vacuum, secure in (
        (4096,'NONE','OFF'), (512,'NONE','OFF'), (512,'NONE','ON'),
        (512,'FULL','FAST'), (1024,'INCREMENTAL','OFF'), (4096,'FULL','ON'),
    ):
        for label, objects, edit, probe, extra, final in plans():
            setup=f'PRAGMA page_size={width}; PRAGMA auto_vacuum={vacuum};'+BASE+objects
            inspect=('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name;'
                     f'SELECT * FROM {final} ORDER BY id; SELECT * FROM audit ORDER BY id;'+extra+
                     'PRAGMA integrity_check;')
            script=(setup,edit,inspect,probe,inspect)
            yield f'{width}-{vacuum}-{secure}-{label}', [
                compare.Step(f'PRAGMA secure_delete={secure};'+q) for q in script
            ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-binding', histories(), 'schema-binding.json'))
