"""Exercise deferred FK state, SQL errors, savepoint rollback and reopened pages."""
import compare
import reopen_check

CHECK = 'PRAGMA defer_foreign_keys; PRAGMA foreign_key_check; SELECT changes(), total_changes(), last_insert_rowid();'
AFTER = 'SELECT name FROM sqlite_schema ORDER BY name; PRAGMA foreign_key_check;'
SHOW = 'SELECT rowid, * FROM c ORDER BY rowid;'
PROBE = [
    ('insert','INSERT INTO c VALUES(3,8);'),
    ('delete','DELETE FROM p WHERE id=2;'),
    ('update','UPDATE p SET id=7 WHERE id=2;'),
    ('drop','DROP TABLE p;'),
]
def scripts():
    for decl in ['',' DEFERRABLE INITIALLY DEFERRED']:
        for defer in [0,1]:
            prefix=('deferred' if decl else 'immediate')+str(defer)+'-'
            base=('PRAGMA foreign_keys=ON; CREATE TABLE p(id INTEGER PRIMARY KEY); '
                  'CREATE TABLE c(k INTEGER PRIMARY KEY,x INTEGER REFERENCES p(id)'+decl+'); '
                  'INSERT INTO p VALUES(1),(2); INSERT INTO c VALUES(1,1),(2,2);')
            for tag,write in PROBE:
                for mode in ('begin','outer','cancel','rewind','repair'):
                    open_tx='SAVEPOINT start;' if mode=='outer' else 'BEGIN;'
                    end='RELEASE start;' if mode=='outer' else 'COMMIT;'
                    lines=[base,open_tx,'PRAGMA defer_foreign_keys='+str(defer)+';','SAVEPOINT point;',write,CHECK,SHOW]
                    if mode=='cancel':
                        lines+=['PRAGMA defer_foreign_keys=OFF;',CHECK]
                    if mode=='rewind':
                        lines+=['ROLLBACK TO point;',CHECK]
                    lines+=['RELEASE point;',end,CHECK]
                    if mode=='repair':
                        if tag=='drop':lines+=['CREATE TABLE p(id INTEGER PRIMARY KEY);']
                        lines+=['INSERT OR IGNORE INTO p VALUES(1),(2),(8);','COMMIT;',CHECK]
                    yield prefix+tag+'-'+mode,lines+[SHOW],AFTER+SHOW
            for tag,body in [
                ('cancel', ['INSERT INTO c VALUES(3,8);','PRAGMA defer_foreign_keys=OFF;','INSERT INTO p VALUES(20);']),
                ('off-save', ['INSERT INTO c VALUES(3,8);','SAVEPOINT s;','PRAGMA defer_foreign_keys=OFF;','ROLLBACK TO s;','RELEASE s;']),
                ('drop-child', ['INSERT INTO c VALUES(3,8);','DROP TABLE c;']),
                ('drop-both', ['DROP TABLE p;','DROP TABLE c;']),
                ('rename', ['INSERT INTO c VALUES(3,8);','ALTER TABLE c RENAME TO child;']),
                ('drop-rollback', ['DROP TABLE p;','ROLLBACK;']),
                ('replace-parent', ['DROP TABLE p;','CREATE TABLE p(id INTEGER PRIMARY KEY);','INSERT INTO p VALUES(1),(2);']),
                ('nested-fail', ['INSERT INTO c VALUES(3,8);','COMMIT;','SAVEPOINT s;','INSERT INTO p VALUES(8);','ROLLBACK TO s;','RELEASE s;']),
                ('unrelated', ['CREATE TABLE bad(x REFERENCES p(nonunique));','INSERT INTO c VALUES(4,1);']),
                ('empty-update', ['CREATE TABLE bad(x REFERENCES p(nonunique));','UPDATE bad SET x=5;']),
                ('unknown-delete', ['CREATE TABLE bad(x REFERENCES absent(y));','DELETE FROM bad;']),
                ('restrict', ['CREATE TABLE b(a REFERENCES p ON DELETE RESTRICT);','INSERT INTO b VALUES(1);','DELETE FROM p WHERE id=1;']),
            ]:
                yield prefix+tag,[base,'BEGIN;','PRAGMA defer_foreign_keys='+str(defer)+';',*body,CHECK,'COMMIT;',CHECK],AFTER
            yield prefix+'outside',[base,'PRAGMA defer_foreign_keys='+str(defer)+';','INSERT INTO c VALUES(4,9);',CHECK,'INSERT INTO c VALUES(5,9);',CHECK],AFTER+SHOW

    for declaration in ('',' DEFERRABLE INITIALLY DEFERRED'):
        label='declared' if declaration else 'normal'
        schema=('PRAGMA foreign_keys=ON; CREATE TABLE p(k INTEGER,y TEXT); '
                'CREATE TABLE bad(x REFERENCES p(k)'+declaration+',y TEXT);')
        for n,stmt in enumerate((
            'DELETE FROM bad;', 'DELETE FROM p;', 'UPDATE p SET k=42;', 'UPDATE p SET y=1;',
            'UPDATE bad SET x=x;', 'UPDATE bad SET y=y;', 'INSERT INTO bad VALUES(NULL,2);',
            "INSERT INTO p VALUES(1,'ok');", "INSERT INTO p SELECT 1,'ok' WHERE 0;",
            'DROP TABLE bad;', 'DROP TABLE p;')):
            yield f'malformed-{label}-{n}',[schema,'BEGIN;',stmt,'COMMIT;'],AFTER
        base=('PRAGMA foreign_keys=ON; CREATE TABLE p(k INTEGER PRIMARY KEY); '
              'CREATE TABLE c(x INTEGER REFERENCES p'+declaration+'); '
              'INSERT INTO p VALUES(1); INSERT INTO c VALUES(1);')
        for k,ops in enumerate((
            ['INSERT INTO c VALUES(1);','DROP TABLE c;'],
            ['INSERT INTO c VALUES(2);','INSERT INTO p VALUES(2);','DROP TABLE c;'],
            ['INSERT INTO c VALUES(2);','PRAGMA main.defer_foreign_keys(OFF);','SAVEPOINT x;','RELEASE x;'],
            ['INSERT INTO c VALUES(2);','PRAGMA defer_foreign_keys(OFF);','INSERT INTO c VALUES(3);'],
            ['INSERT INTO c VALUES(2);','PRAGMA defer_foreign_keys;','PRAGMA defer_foreign_keys=ON;'],
            ['INSERT INTO c VALUES(2);','SAVEPOINT x;','DELETE FROM c;','ROLLBACK TO x;','RELEASE x;'],
            ['INSERT INTO c VALUES(2);','SAVEPOINT x;','DROP TABLE c;','ROLLBACK TO x;','RELEASE x;'],
            ['INSERT INTO c VALUES(2);','DROP TABLE c;','CREATE TABLE c(x);','INSERT INTO c VALUES(8);'],
            ['INSERT INTO c VALUES(2);','UPDATE c SET rowid=9 WHERE x=2;','COMMIT;','DELETE FROM c WHERE rowid=9;'],
        )):
            yield f'persist-{label}-{k}',[base,'BEGIN;','PRAGMA defer_foreign_keys=ON;',*ops,CHECK,'COMMIT;',CHECK],AFTER

    for i,op in enumerate(('INSERT INTO p VALUES(1);','INSERT INTO p VALUES(0);','UPDATE p SET id=0;')):
        yield f'implicit-rollback-{i}',[
            'PRAGMA foreign_keys=ON; CREATE TABLE p(id INTEGER PRIMARY KEY CHECK(id>0)); INSERT INTO p VALUES(1);',
            'PRAGMA defer_foreign_keys=ON;',op,CHECK],AFTER
    for i,op in enumerate(('DROP TABLE p;', 'INSERT INTO p SELECT 2;')):
        yield f'nonempty-mismatch-{i}',[
            'PRAGMA foreign_keys=ON;CREATE TABLE p(k);INSERT INTO p VALUES(1);CREATE TABLE bad(x REFERENCES p(k));',
            op, CHECK],AFTER
    for i,op in enumerate(('', 'DELETE FROM c;')):
        yield f'incompatible-replacement-{i}',[
            'PRAGMA foreign_keys=ON;CREATE TABLE p(k INTEGER PRIMARY KEY);INSERT INTO p VALUES(1);',
            'CREATE TABLE c(x REFERENCES p(k) DEFERRABLE INITIALLY DEFERRED);INSERT INTO c VALUES(1);',
            'BEGIN;', 'DROP TABLE p;', 'CREATE TABLE p(k);', op,'COMMIT;',CHECK,'ROLLBACK;'],AFTER

def read_scripts():
    base = "PRAGMA foreign_keys=ON;CREATE TABLE p(id INTEGER PRIMARY KEY,x INT);INSERT INTO p VALUES(1,2);CREATE TABLE c(x REFERENCES p);CREATE VIEW v AS SELECT * FROM p;CREATE VIEW constant AS SELECT 1;"
    for i,op in enumerate((
        "select 1",
        "select sqlite_version()",
        "select count(*)",
        "values(1)",
        "select 1 where 0",
        "select 1 union all select 2",
        "select * from (select 1)",
        "select * from (values(1))",
        "with q(x) as (values(2)) select x from q",
        "with q as (select * from p) select 1",
        "with q as (select * from p) select * from q",
        "select * from p",
        "select * from p where 0",
        "select * from p limit 0",
        "select 1 from p",
        "select x from p",
        "select x from p where id=5",
        "select sum(x) from p",
        "select count(*) from p",
        "select (select id from p)",
        "select 1 where exists(select 1 from p)",
        "select count(*) from sqlite_schema",
        "select * from v",
        "select * from constant",
        "select * from json_each('[1,2]')",
        "select * from pragma_table_info('p')",
        "select * from missing",
        "select nope from p",
        "select abs(-9223372036854775808) from p",
        "select abs(-9223372036854775808)",
        "select id from p union select 1",
        "select 1 in (select 1 from p)",
        "select 1 in (1,2)",
        "select 1 from (select * from p)",
        "select name from sqlite_master",
        "EXPLAIN SELECT * FROM p",
        "EXPLAIN QUERY PLAN SELECT * FROM p",
        "pragma foreign_key_check",
        "pragma foreign_key_check(c)",
        "pragma foreign_key_list(c)",
        "pragma table_info(p)",
        "pragma index_list(p)",
        "pragma collation_list",
        "pragma schema_version",
        "pragma user_version",
        "pragma data_version",
        "pragma application_id",
        "pragma integrity_check",
        "pragma quick_check",
        "pragma page_size",
        "pragma page_count",
        "pragma freelist_count",
        "pragma journal_mode",
        "pragma foreign_keys",
        "pragma synchronous",
        "pragma cache_size",
        "pragma recursive_triggers",
        "pragma query_only",
        "pragma user_version=1",
        "pragma application_id=1",
        "pragma foreign_keys=off",
        "pragma main.defer_foreign_keys",
        "pragma temp_store",
        "pragma busy_timeout",
        "pragma encoding",
        "pragma compile_options",
        "pragma auto_vacuum",
        "pragma unknown",
        "create table if not exists p(y)",
        "update p set x=x where 0",
        "delete from p where 0",
        "insert into p select * from p where 0",
        "reindex",
        "analyze",
        "EXPLAIN SELECT 1",
        "EXPLAIN QUERY PLAN SELECT 1",
        "PRAGMA index_xinfo(missing)",
        "PRAGMA table_info(missing)",
        "PRAGMA foreign_key_check(missing)",
        "PRAGMA foreign_key_list(missing)",
        "PRAGMA index_list(missing)",
        "PRAGMA incremental_vacuum",
        "PRAGMA secure_delete",
        "PRAGMA analysis_limit",
        "PRAGMA locking_mode",
        "PRAGMA journal_size_limit",
        "PRAGMA journal_mode=delete",
        "PRAGMA wal_autocheckpoint",
        "PRAGMA read_uncommitted",
        "PRAGMA schema_version",
        "select 1 is distinct from 2",
        "select 1 in c",
        "values((select x from p))",
        "with q(a) as (select 1) select a from q",
        "WITH x AS (values(2)), y AS (SELECT * FROM p) SELECT * FROM x",
        "WITH x AS (SELECT * FROM p), y AS (SELECT * FROM x) SELECT * FROM y",
        "select case when 0 then (select x from p) end",
        "PRAGMA main.table_info(p)",
        "PRAGMA page_size=1024",
        "PRAGMA busy_timeout=1000",
        "PRAGMA collation_list",
        "PRAGMA cache_spill",
        "PRAGMA module_list",
        "SELECT * FROM (VALUES(1),(2))",
        "SELECT 1 + (select 2)",
        "WITH p as (select 2) select * from p",
        "SELECT 1 WHERE EXISTS(SELECT 1)",
        "select 1 where 1 in c",
        "select 1 from (select 1) a join (select 2) b",
    )):
        yield f'read-reset-{i}',[base,'PRAGMA defer_foreign_keys=ON;',op+';','PRAGMA defer_foreign_keys;'],AFTER
    for i,op in enumerate(('SELECT * FROM p;', 'SELECT COUNT(*) FROM p;', 'PRAGMA foreign_key_check;',
                           'PRAGMA table_info(c);','EXPLAIN QUERY PLAN SELECT * FROM p;')):
        yield f'read-hold-{i}',[base,'BEGIN;', 'PRAGMA defer_foreign_keys=ON;',op,'PRAGMA defer_foreign_keys;',
                              'INSERT INTO c VALUES(7);','COMMIT;','ROLLBACK;','PRAGMA defer_foreign_keys;'],AFTER
    for i,op in enumerate(('SELECT * FROM p;', 'SELECT 1;', 'PRAGMA foreign_key_check;',
                           'PRAGMA foreign_keys;', 'WITH q AS (SELECT * FROM p) SELECT * FROM q;')):
        yield f'read-next-dml-{i}',[base,'PRAGMA defer_foreign_keys=ON;',op,'BEGIN;','INSERT INTO c VALUES(7);',CHECK,
                                  'INSERT INTO p VALUES(7,8);','COMMIT;','SELECT * FROM c;'],AFTER+'SELECT * FROM c;'

def cases():
    for tag,statements,reopen in [*scripts(), *read_scripts()]:
        yield tag,[compare.Step('\n'.join(statements)+'\n',stdin=True), compare.Step(reopen,('-quote','-header'))]

if __name__=='__main__':
    raise SystemExit(reopen_check.main('deferred-fk',cases(),'foreign-tx.json'))
