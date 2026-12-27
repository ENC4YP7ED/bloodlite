"""Reopen before and after schema edits, their dependents and recovery DML."""
import compare
import reopen_check


BOARD = ("CREATE VIEW board(k,caption,points) AS "
         "SELECT id,label,score FROM item WHERE live=1;")
TOTALS = "CREATE VIEW totals AS SELECT k,points+1 AS adjusted FROM board;"
AUDIT = ("CREATE TRIGGER mark AFTER UPDATE OF score ON item "
         "WHEN NEW.score<>OLD.score BEGIN "
         "INSERT INTO trail(ref,prev,nxt,tag) VALUES(NEW.id,OLD.score,NEW.score,'score'); END;")
WRITE_VIEW = ("CREATE TRIGGER edit INSTEAD OF UPDATE OF points ON board BEGIN "
              "UPDATE item SET score=NEW.points WHERE id=OLD.k; END;")
RANK = "CREATE INDEX ranked ON item(score DESC,label) WHERE live=1;"
EXPR = "CREATE INDEX initials ON item(lower(label),score DESC) WHERE live=1;"
READ = "SELECT * FROM board ORDER BY k;"
TOUCH = "UPDATE item SET score=score+4 WHERE id=2;"
BUMP = "UPDATE item SET points=points+4 WHERE id=2;"
RENAME = "ALTER TABLE item RENAME COLUMN score TO points;"
DROP = "ALTER TABLE item DROP COLUMN spare;"


def plans():
    # The view exports stable aliases even while the base column names change.
    yield 'cascade', BOARD+TOTALS+AUDIT+RANK, RENAME, BUMP+READ+"SELECT * FROM totals ORDER BY k;", 0
    yield 'quoted', BOARD+AUDIT+EXPR, 'ALTER TABLE item RENAME COLUMN score TO "unit score";', (
        'UPDATE item SET "unit score"=21 WHERE id=1;'+READ), 0
    yield 'view-write', BOARD+AUDIT+WRITE_VIEW, RENAME, (
        "UPDATE board SET points=points+2 WHERE k=1;"+READ), 0
    yield 'literal', BOARD+AUDIT+EXPR, 'ALTER TABLE item RENAME COLUMN label TO "item label";', (
        'UPDATE item SET "item label"=upper("item label"),score=9 WHERE id=1;'+READ), 0
    yield 'drop-middle', BOARD+AUDIT+RANK, DROP, TOUCH+READ, 0
    yield 'drop-after-rename', BOARD+AUDIT+EXPR, RENAME+DROP, BUMP+READ, 0
    yield 'drop-reuse', BOARD+AUDIT, DROP+"ALTER TABLE item ADD COLUMN spare TEXT DEFAULT 'again';", (
        "UPDATE item SET score=13,spare='fresh' WHERE id=3;"+READ), 0

    # Restart only after closing the transaction or savepoint.
    yield 'inner-rollback', BOARD+AUDIT+RANK, (
        "BEGIN;"+TOUCH+"SAVEPOINT edit1;"+RENAME+BUMP+DROP+
        "ROLLBACK TO edit1; RELEASE edit1; COMMIT;"), TOUCH+READ, 0
    yield 'outer-rollback', BOARD+AUDIT+EXPR, (
        "SAVEPOINT outer1;"+RENAME+"SAVEPOINT inner1;"+BUMP+DROP+
        "RELEASE inner1; ROLLBACK TO outer1; RELEASE outer1;"), TOUCH+READ, 0
    yield 'release', BOARD+AUDIT+RANK, (
        "SAVEPOINT s;"+RENAME+BUMP+DROP+"RELEASE s;"), BUMP+READ, 0
    yield 'rollback-drop', BOARD+AUDIT, (
        "BEGIN;"+RENAME+"SAVEPOINT s; DROP TRIGGER mark;"+DROP+
        "ROLLBACK TO s; RELEASE s;"+BUMP+"COMMIT;"), BUMP+READ, 0

    # A rejected migration has its own CLI invocation. Inspect the old schema
    # after restarting, remove only the blocking dependency and retry.
    yield 'blocked-view', "CREATE VIEW hold AS SELECT id,spare FROM item;", DROP, (
        "DROP VIEW hold;"+DROP+TOUCH), 1
    yield 'blocked-trigger', (
        "CREATE TRIGGER hold AFTER UPDATE ON item BEGIN "
        "INSERT INTO trail(ref,tag) VALUES(OLD.id,NEW.spare); END;"), DROP, (
        "DROP TRIGGER hold;"+DROP+TOUCH), 1
    yield 'blocked-key', "CREATE INDEX hold ON item(spare,score);", DROP, (
        "DROP INDEX hold;"+DROP+TOUCH), 1
    yield 'blocked-predicate', "CREATE INDEX hold ON item(score) WHERE spare IS NOT NULL;", DROP, (
        "DROP INDEX hold;"+DROP+TOUCH), 1
    yield 'name-conflict', BOARD+AUDIT+RANK, (
        "ALTER TABLE item RENAME COLUMN score TO label;"), RENAME+BUMP+READ, 1


def histories():
    for width in (512,4096):
        for kind,suffix in (('rowid',''),('pk',' WITHOUT ROWID')):
            setup = (f"PRAGMA page_size={width};"
                     "CREATE TABLE item(id INTEGER PRIMARY KEY,label TEXT,spare TEXT,"
                     f"score INT NOT NULL,live INT){suffix};"
                     "CREATE TABLE trail(seq INTEGER PRIMARY KEY,ref INT,prev INT,nxt INT,tag TEXT);"
                     "INSERT INTO item VALUES(3,'score',NULL,6,0),(1,'label','x',7,1),"
                     "(4,'middle','spare',5,1),(2,'last','abc',3,1);")
            inspect = ("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name;"
                       "PRAGMA table_info(item); SELECT * FROM item ORDER BY id;"
                       "SELECT * FROM trail ORDER BY seq; PRAGMA integrity_check;")
            for label,objects,edit,probe,code in plans():
                script = (setup+objects, edit, inspect, probe, inspect)
                yield f'{width}-{kind}-{label}', [
                    compare.Step('PRAGMA secure_delete=OFF;'+sql, expected_exit=code if i==1 else 0)
                    for i,sql in enumerate(script)
                ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-dependents', histories(), 'schema-dependents.json'))
