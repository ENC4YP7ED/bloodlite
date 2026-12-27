"""Cross-object references with old and new names in several SQL scopes."""
import compare
import reopen_check


def updates():
    row = " WHERE id=OLD.k;"
    for i, key in enumerate(("score", '"score"', "[score]", "`score`")):
        yield 'quote'+str(i), f'UPDATE item SET {key}=NEW.score'+row
    yield 'self', 'UPDATE item SET score=item.score+NEW.score'+row
    yield 'alias', 'UPDATE item SET score=NEW.score+score, note=\'score\''+row
    yield 'tuple', 'UPDATE item SET (note,score)=(\'score\',NEW.score)'+row
    yield 'nested', 'UPDATE item SET score=(SELECT NEW.score)'+row
    yield 'shadow', 'UPDATE item SET score=NEW.score+(SELECT score FROM cfg WHERE id=OLD.k)'+row
    yield 'joined', 'UPDATE item SET score=cfg.score+NEW.score FROM cfg WHERE item.id=cfg.id AND item.id=OLD.k;'
    yield 'cross', 'UPDATE cfg SET score=score+1'+row+'UPDATE item SET score=NEW.score'+row
    yield 'other', 'UPDATE cfg SET score=NEW.score'+row
    yield 'insert', "INSERT INTO item(id,score,note) VALUES(NEW.k+10,NEW.score,'score');"
    yield 'replace', "INSERT OR REPLACE INTO item(id,score,note) VALUES(NEW.k,NEW.score,'score');"
    yield 'upsert', ("INSERT INTO item(id,score,note) VALUES(NEW.k,NEW.score,'score') "
                     "ON CONFLICT(id) DO UPDATE SET score=excluded.score;")
    yield 'delete', "DELETE FROM item WHERE id=OLD.k AND score=OLD.score;"


def histories():
    for width in (512,4096):
        for kind,suffix in (('rowid',''),('pk',' WITHOUT ROWID')):
            setup = (f"PRAGMA page_size={width};"
                     f"CREATE TABLE item(id INTEGER PRIMARY KEY,score INT,note TEXT){suffix};"
                     "CREATE TABLE cfg(id INTEGER PRIMARY KEY,score INT);"
                     "INSERT INTO item VALUES(1,11,'base'),(2,31,'score');"
                     "INSERT INTO cfg VALUES(1,4),(2,6);"
                     "CREATE VIEW board(k,score) AS SELECT id,score FROM item;"
                     "CREATE TRIGGER edit INSTEAD OF UPDATE OF score ON board BEGIN ")
            rename = 'ALTER TABLE item RENAME COLUMN score TO "new score";'
            inspect = ("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name;"
                       "SELECT * FROM item ORDER BY id;SELECT * FROM cfg ORDER BY id;"
                       "SELECT * FROM board ORDER BY k;PRAGMA integrity_check;")
            probe = "UPDATE board SET score=score+9 WHERE k=1;"
            for label,body in updates():
                script = (setup+body+" END;",rename,inspect,probe,inspect)
                yield f'{width}-{kind}-{label}', [
                    compare.Step('PRAGMA secure_delete=OFF;'+sql,expected_exit=0) for sql in script
                ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('trigger-scope',histories(),'trigger-scope.json'))
