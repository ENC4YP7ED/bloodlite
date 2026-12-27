"""Paired DELETE ordering on rowid tables and WITHOUT ROWID primary leaves."""
import compare
import reopen_check


def histories():
    layouts = [
        ('rowid', 'k INTEGER PRIMARY KEY,name TEXT,n INT,active INT,body TEXT)'),
        ('key', 'k INT PRIMARY KEY,name TEXT,n INT,active INT,body TEXT) WITHOUT ROWID'),
        ('compound', 'k INT,name TEXT,n INT,active INT,body TEXT,PRIMARY KEY(name DESC,k)) WITHOUT ROWID'),
    ]
    indexes = [
        ('desc', 'n DESC,name', ''),
        ('asc', 'n,name DESC', ''),
        ('partial', 'n DESC,name', ' WHERE active=1'),
    ]
    tests = [
        ('lt', 'score<2'), ('gt', 'score>2'), ('between', 'score BETWEEN 1 AND 4'),
        ('eq', 'score=1'), ('window', 'score>=1 AND score<4'),
        ('trailing', "name<'t3'"), ('pk', 'k>3'), ('other', 'active=0'),
        ('partial', 'active=1 AND score<4'), ('filter', 'score<5 AND k%2=1'),
        ('reverse', '4>score'), ('remainder', 'score%3=0'),
        ('prefix', "score<4 AND name>'t0'"), ('suffix', "score=1 AND name>='t1'"),
        ('full', 'score>=0'), ('mid', 'score>2 AND active=1'),
    ]
    rows = ','.join(f"({k},'t{k%5}',{k%7},{k%2},'abc{k}')" for k in range(1,12))
    check = 'SELECT * FROM t ORDER BY k;PRAGMA integrity_check;'
    rename = 'ALTER TABLE t RENAME COLUMN n TO score;'
    for pk, schema in layouts:
        for index, key, predicate in indexes:
            for width, mode in ((1024, 'OFF'), (512, 'FAST'), (4096, 'ON')):
                setup = (f'PRAGMA page_size={width};PRAGMA secure_delete={mode};'
                         f'CREATE TABLE t({schema};INSERT INTO t VALUES {rows};'
                         f'CREATE INDEX q ON t({key}){predicate};')
                if width == 4096:
                    setup += "CREATE TABLE pad(s TEXT DEFAULT '" + "p" * (width-148) + "');"
                for name, query in tests:
                    if width != 1024 and name not in ('lt', 'trailing', 'pk', 'partial', 'mid'):
                        continue
                    statement = f'DELETE FROM t WHERE {query};'
                    if mode == 'FAST':
                        statement = ('SAVEPOINT probe;' + statement + 'ROLLBACK TO probe;'
                                     + statement + 'RELEASE probe;')
                    change = f'PRAGMA secure_delete={mode};' + statement
                    yield f'{width}-{mode}-{pk}-{index}-{name}', [
                        compare.Step(q) for q in (setup, rename, change, check)
                    ]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('delete-secure', histories(), 'delete-secure.json'))

