"""Main-schema object definitions preserve the unqualified SQL tokens on disk."""
import compare
import reopen_check


def step(sql):
    return compare.Step(sql, ('-quote', '-header'))


def cases():
    init=step('CREATE TABLE t(a INTEGER,b TEXT);INSERT INTO t VALUES(1,\'one\'),(2,\'two\');')
    inspect=step('SELECT type,name,tbl_name,rootpage,sql FROM sqlite_schema ORDER BY rowid;')
    for kind,body in (
        ('INDEX',' ON t(a)'),
        ('UNIQUE INDEX',' ON t(b COLLATE NOCASE DESC) WHERE a>0'),
        ('VIEW','(a,b) AS SELECT a,b FROM main.t'),
        ('TRIGGER',' AFTER INSERT ON main.t BEGIN SELECT 1; END'),
    ):
        for j,name in enumerate(('main.x', '"MaIn" /*header*/ . [Object Name]', 'main."a.b"', '[main].`a``b`', 'MAIN . "λ"')):
            create=step('CREATE '+kind+' '+name+body+';')
            quiet=step('CREATE '+kind+' IF NOT EXISTS '+name+body+';')
            drop=step('DROP '+kind.split()[-1]+' '+name+';')
            yield f'{kind}-create-{j}', [init,create,inspect,quiet,inspect,drop,inspect]
            yield f'{kind}-rollback-{j}', [init,step('BEGIN;'+create.sql+'ROLLBACK;'),inspect]
        for j,name in enumerate(('main.sqlite_foo','main.t','bad.x','main.')):
            yield f'{kind}-name-{j}', [init,step('CREATE '+kind+' '+name+body+';'),inspect]
        existing=step('CREATE '+kind+' main.x'+body+';')
        yield f'{kind}-duplicate',[init,existing,existing,inspect]
    view=step('CREATE VIEW main.v AS SELECT * FROM t;')
    idx=step('CREATE INDEX main.x ON t(a);')
    for i,sql in enumerate((
        'CREATE INDEX main.z ON main.t(a);',
        'CREATE INDEX main.z ON t(missing);',
        'CREATE INDEX main.z ON missing(a);',
        'CREATE INDEX main.z ON v(a);',
        'CREATE VIEW main.x AS SELECT 1;',
        'CREATE VIEW IF NOT EXISTS main.x AS SELECT 1;',
        'CREATE TRIGGER main.z AFTER INSERT ON v BEGIN SELECT 1;END;',
        'CREATE TRIGGER main.z BEFORE INSERT ON v BEGIN SELECT 1;END;',
        'CREATE TRIGGER main.z INSERT ON v BEGIN SELECT 1;END;',
        'CREATE TRIGGER main.z INSTEAD OF INSERT ON t BEGIN SELECT 1;END;',
        'CREATE TRIGGER main.z AFTER INSERT ON missing BEGIN SELECT 1;END;',
        'CREATE VIEW main.z AS SELECT ?;',
    )):
        yield f'error-{i}',[init,view,idx,step(sql),inspect]
    yield 'reopen-all',[
        init,idx,view,
        step('CREATE TRIGGER main.tr AFTER INSERT ON t BEGIN UPDATE t SET b=upper(new.b) WHERE a=new.a; END;'),
        inspect,step("INSERT INTO main.t VALUES(3,'three');"),step("SELECT * FROM main.v ORDER BY a;"),
        step('DROP TRIGGER main.tr;DROP INDEX main.x;DROP VIEW main.v;'),inspect,
    ]
    yield 'view-trigger',[init,view,
        step('CREATE TRIGGER main.tr INSTEAD OF INSERT ON v BEGIN INSERT INTO t VALUES(new.a,new.b); END;'),
        inspect,step("INSERT INTO v VALUES(3,'three');"),step('SELECT * FROM t ORDER BY a;')]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('qualified-objects',cases(),'qualified-objects.json'))
