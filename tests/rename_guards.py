"""Rename guards for aliases, nested scopes and legacy mode."""
import compare
import reopen_check
from rename_scopes import BASE, COLUMN, TABLE, SCHEMA


def plans():
    for label, sql, edit in (
        ('nested-cte', 'SELECT item.id,(WITH item AS (SELECT id,rating AS score FROM audit) SELECT score FROM item WHERE id=1) AS n FROM item', TABLE),
        ('several-cte', 'WITH q AS (SELECT id,score FROM item),item2(id,score) AS (SELECT id,rating FROM audit) SELECT * FROM item2', COLUMN),
        ('nested-derived', 'SELECT item.id,item.score FROM (SELECT id,rating AS score FROM audit) AS item', TABLE),
        ('derived-self', 'SELECT item.id,item.score FROM (SELECT id,score FROM item) AS item', TABLE),
        ('inner-alias', 'SELECT i.id,(SELECT i.rating FROM audit i WHERE i.id=1) AS n FROM item AS i', COLUMN),
        ('implicit-order', 'SELECT id,note score FROM item ORDER BY score', COLUMN),
        ('output-order', 'SELECT id,score AS score FROM item ORDER BY score', COLUMN),
        ('quoted', 'SELECT "item"."id","item"."score" FROM "item" AS "item"', TABLE),
        ('cte-quoted', 'WITH "item"("id","score") AS (SELECT id,rating FROM audit) SELECT "id","score" FROM "item"', COLUMN),
        ('legacy-column', 'SELECT id,score FROM item', 'PRAGMA legacy_alter_table=ON;'+COLUMN),
        ('legacy-table', 'SELECT id,score FROM item', 'PRAGMA legacy_alter_table=ON;'+TABLE),
        ('legacy-invalid', 'SELECT id,score FROM missing', 'PRAGMA legacy_alter_table=ON;'+TABLE),
        ('legacy-invalid-col', 'SELECT id,score FROM missing', 'PRAGMA legacy_alter_table=ON;'+COLUMN),
        ('main-qualified-cte', 'WITH item AS (SELECT id,rating AS score FROM audit) SELECT id,score FROM main.item', TABLE),
        ('cte-second', 'WITH q AS (SELECT id,rating FROM audit), item AS (SELECT id,rating AS score FROM q) SELECT item.id,item.score FROM item', TABLE),
        ('star-cte', 'WITH q AS (SELECT * FROM item) SELECT score FROM q', COLUMN),
        ('union', 'SELECT id,score FROM item UNION ALL SELECT id,rating FROM audit', COLUMN),
        ('parameterless', 'SELECT 1 AS score,2 AS item', TABLE),
        ('shadow-alias-col', 'SELECT i.id,a.rating score FROM item i JOIN audit a ON i.id=a.id ORDER BY score', COLUMN),
        ('renamed-table-alias', 'SELECT i.id,i.score FROM item i JOIN audit fresh ON i.id=fresh.id', TABLE),
        ('unrelated-pragma', "SELECT name FROM pragma_table_info('audit')", TABLE),
        ('unrelated-function', "SELECT value FROM json_each('[1,2]')", TABLE),
        ('missing-alias-qualified', 'SELECT tag FROM main.missing', COLUMN),
        ('missing-qualified', 'SELECT m.score FROM missing AS m', TABLE),
        ('column-rowid', 'SELECT rowid,score FROM item', COLUMN),
    ):
        yield label, 'CREATE VIEW v AS '+sql+';', edit
    yield 'cascade-third', ('CREATE VIEW x AS SELECT * FROM item;CREATE VIEW y AS SELECT * FROM x;'
                             'CREATE VIEW v AS SELECT score FROM y;'), COLUMN
    yield 'invalid-savepoint', 'CREATE VIEW v AS SELECT id FROM missing;', 'SAVEPOINT s;'+TABLE+'RELEASE s;'


def histories():
    for width, secure in ((4096,'OFF'),(512,'ON')):
        for label, objects, edit in plans():
            setup = f'PRAGMA page_size={width};'+BASE+objects
            steps = (setup,edit,SCHEMA,'SELECT count(*) FROM audit;',SCHEMA)
            yield f'{width}-{label}', [compare.Step(f'PRAGMA secure_delete={secure};'+q) for q in steps]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('rename-guards',histories(),'rename-guards.json'))
