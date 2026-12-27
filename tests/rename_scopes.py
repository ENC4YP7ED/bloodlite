"""Cross-process ALTER TABLE renames with view scopes and schema errors."""
import compare
import reopen_check


BASE = ("CREATE TABLE item(id INTEGER PRIMARY KEY,score INT,note TEXT);"
        "CREATE TABLE audit(id INTEGER PRIMARY KEY,rating INT,note TEXT);"
        "INSERT INTO item VALUES(1,7,'base'),(2,9,'score');"
        "INSERT INTO audit VALUES(1,57,'old'),(2,39,'score');")
COLUMN = "ALTER TABLE item RENAME COLUMN score TO rating;"
TABLE = "ALTER TABLE item RENAME TO fresh;"
SCHEMA = ("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name;"
          "PRAGMA schema_version;PRAGMA integrity_check;")


def plans():
    for label, sql in (
        ('shadow', 'WITH item(id,score) AS (SELECT id,rating FROM audit) SELECT id,score FROM item'),
        ('shadow-star', 'WITH item AS (SELECT id,rating AS score FROM audit) SELECT * FROM item'),
        ('shadow-alias', 'WITH item AS (SELECT id,rating AS score FROM audit) SELECT a.id,a.score FROM item a'),
        ('cte-local', 'WITH q(id,score) AS (SELECT id,score FROM item) SELECT id,score FROM q'),
        ('cte-alias', 'WITH q AS (SELECT id,score AS score FROM item) SELECT q.id,q.score FROM q'),
        ('cte-bind', 'WITH q AS (SELECT id,score FROM item) SELECT id,score FROM q'),
        ('cte-order', 'WITH q AS (SELECT id,score AS n FROM item) SELECT id,n FROM q ORDER BY id'),
        ('cte-merge', 'WITH q AS (SELECT id,rating AS score FROM audit) SELECT a.id,a.score,q.score AS prior FROM item a JOIN q ON a.id=q.id'),
        ('qualified', 'SELECT item.id,item.score FROM main.item'),
        ('reverse-comma', 'SELECT i.id,i.score FROM audit a,item i WHERE a.id=i.id'),
        ('joined', 'SELECT i.id,score FROM audit a JOIN item i ON a.id=i.id'),
        ('ambiguous', 'SELECT i.id,score FROM item i JOIN audit a ON i.id=a.id'),
        ('comma-ambiguous', 'SELECT i.id,score FROM item i,audit a WHERE i.id=a.id'),
        ('alias-clash', 'SELECT i.id,a.rating AS score FROM item i JOIN audit a ON i.id=a.id ORDER BY score'),
        ('anonymous', 'SELECT id,score FROM (SELECT id,score FROM item) AS s'),
        ('alias-decl', 'SELECT score.id,score.score FROM item AS score'),
        ('nested-outer', 'SELECT i.id,(SELECT i.score FROM audit a WHERE a.id=i.id) AS n FROM item i'),
        ('unrelated', 'SELECT id,rating AS score FROM audit'),
    ):
        yield 'col-'+label, 'CREATE VIEW v AS '+sql+';', COLUMN, 'SELECT * FROM v ORDER BY id;'
    for label, sql in (
        ('alias', 'SELECT item.id,item.rating FROM audit AS item'),
        ('same', 'SELECT item.id,item.score FROM item AS item'),
        ('joined', 'SELECT i.id,item.rating,i.score FROM item i JOIN audit item ON i.id=item.id'),
        ('qualified', 'SELECT item.id,item.score FROM main.item'),
        ('comma', 'SELECT i.id,i.score FROM audit a,item i WHERE a.id=i.id'),
        ('shadow', 'WITH item(id,score) AS (SELECT id,rating FROM audit) SELECT id,score FROM item'),
        ('shadow-alias', 'WITH item AS (SELECT id,rating AS score FROM audit) SELECT item.id,item.score FROM item'),
        ('cte', 'WITH q AS (SELECT id,score FROM item) SELECT id,score FROM q'),
        ('cte-alias', 'WITH q AS (SELECT id,score FROM item) SELECT item.id,item.score FROM q item'),
        ('nested', 'SELECT item.id,(SELECT item.rating FROM audit AS item WHERE item.id=1) AS n FROM item'),
    ):
        yield 'tbl-'+label, 'CREATE VIEW v AS '+sql+';', TABLE, 'SELECT * FROM v ORDER BY id;'
    for label, sql in (
        ('missing-table', 'SELECT * FROM missing'),
        ('missing-field', 'SELECT absent FROM item'),
        ('missing-alias', 'SELECT z.score FROM item'),
        ('ambiguous', 'SELECT id FROM item JOIN audit ON item.id=audit.id'),
        ('unrelated', 'SELECT score FROM audit'),
    ):
        for mode, edit in (('col',COLUMN),('tbl',TABLE)):
            yield mode+'-error-'+label, 'CREATE VIEW v AS '+sql+';', edit, 'SELECT * FROM audit ORDER BY id;'
    for label, sql in (
        ('cascade', 'CREATE VIEW first AS SELECT id,score FROM item;CREATE VIEW v AS SELECT id,score FROM first;'),
        ('cascade-alias', 'CREATE VIEW first AS SELECT id,score AS score FROM item;CREATE VIEW v AS SELECT id,score FROM first;'),
        ('cascade-star', 'CREATE VIEW first AS SELECT * FROM item;CREATE VIEW v AS SELECT id,score FROM first;'),
    ):
        yield label, sql, COLUMN, 'SELECT * FROM v ORDER BY id;'


def histories():
    for width, vacuum, secure in ((4096,'NONE','OFF'),(512,'FULL','FAST'),(1024,'INCREMENTAL','ON')):
        for label, objects, edit, probe in plans():
            setup = f'PRAGMA page_size={width};PRAGMA auto_vacuum={vacuum};'+BASE+objects
            steps = (setup,edit,SCHEMA,probe,SCHEMA)
            yield f'{width}-{label}', [compare.Step(f'PRAGMA secure_delete={secure};'+q) for q in steps]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('rename-scopes',histories(),'rename-scopes.json'))
