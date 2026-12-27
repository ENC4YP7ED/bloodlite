"""Independent, file-backed checks of secondary effects across process restarts.

Run with a pinned 3.55.0 shell and a separate BloodLite CLI. No volatile time,
host settings, random keys or concurrent locks. Raw equality is required even
for failures. A nonzero exit from the driver represents unresolved differences.
"""
import compare
import reopen_check


def histories():
    for width in (512, 4096):
        for kind in ('trigger', 'cascade', 'deferred', 'upsert', 'schema', 'partial'):
            setup = (f'PRAGMA page_size={width}; '
                     'CREATE TABLE account(k INTEGER PRIMARY KEY, label TEXT UNIQUE, n INT NOT NULL); '
                     "INSERT INTO account VALUES (1,'one',1),(2,'two',2),(3,'three',3); ")
            read = ("SELECT k,label,n FROM account ORDER BY k; "
                    "SELECT type,name,sql FROM sqlite_schema ORDER BY name; ")
            start = "PRAGMA foreign_keys=ON; BEGIN; SAVEPOINT before_edit; "
            if kind == 'trigger':
                setup += ("CREATE TABLE events(who INTEGER,oldn INTEGER,newn INTEGER); "
                          "CREATE TRIGGER log_update AFTER UPDATE OF n ON account "
                          "WHEN new.n!=old.n BEGIN INSERT INTO events VALUES(old.k,old.n,new.n); END;")
                edit = "UPDATE account SET n=n+4 WHERE k<=2;"
                read += "SELECT rowid,who,oldn,newn FROM events ORDER BY rowid;"
            elif kind in ('cascade','deferred'):
                rule = ('ON UPDATE CASCADE ON DELETE SET NULL' if kind == 'cascade'
                        else 'DEFERRABLE INITIALLY DEFERRED')
                setup += ("CREATE TABLE orders(id INTEGER PRIMARY KEY,owner INT REFERENCES "
                          f"account(k) {rule}); INSERT INTO orders VALUES(10,1),(20,2),(21,2);")
                edit = ("UPDATE account SET k=8 WHERE k=1; DELETE FROM account WHERE k=2;"
                        if kind=='cascade' else
                        "UPDATE orders SET owner=9 WHERE owner=1; INSERT INTO account VALUES(9,'nine',9);")
                read += "SELECT id,quote(owner) FROM orders ORDER BY id; PRAGMA foreign_key_check;"
            elif kind == 'upsert':
                edit = ("INSERT INTO account VALUES(4,'two',8),(5,'five',5) "
                        "ON CONFLICT(label) DO UPDATE SET n=n+excluded.n RETURNING k,label,n;")
            elif kind == 'partial':
                setup += "CREATE INDEX positive ON account(n DESC,label) WHERE n>1;"
                edit = "UPDATE account SET n=4-n; REINDEX positive;"
            else:
                setup += "CREATE VIEW visible AS SELECT k,label FROM account WHERE n>1;"
                edit = ("ALTER TABLE account RENAME COLUMN label TO title; "
                        "ALTER TABLE account ADD COLUMN extra INT DEFAULT 9; "
                        "ALTER TABLE account RENAME COLUMN title TO label;")
                read += "SELECT k,label FROM visible ORDER BY k;"
            for mode,end in [('commit', 'RELEASE before_edit; COMMIT;'),
                             ('undo', 'ROLLBACK TO before_edit; RELEASE before_edit; COMMIT;'),
                             ('failure', "INSERT INTO account VALUES(2,'one',77); COMMIT;")]:
                # Run verification even when the previous process returned an error.
                yield f'{width}-{kind}-{mode}', [
                    compare.Step(setup), compare.Step(start + edit + ' ' + end, expected_exit=int(mode=='failure')),
                    compare.Step(read + "PRAGMA integrity_check;"),
                    compare.Step("BEGIN; UPDATE account SET n=n+1 WHERE k=3; COMMIT; SELECT changes();"),
                    compare.Step(read + "PRAGMA integrity_check;")]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-effects', histories(), 'schema-effects.json'))
