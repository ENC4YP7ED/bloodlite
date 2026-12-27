"""Reopen between the individual schema and partial-index effects."""
import compare
import reopen_check


def histories():
    for width in (512, 1024, 4096):
        for mode in ('OFF', 'FAST', 'ON'):
            settings = f'PRAGMA secure_delete={mode}; '
            ddl = (f'PRAGMA page_size={width}; ' + settings +
                   'CREATE TABLE entries(k INTEGER PRIMARY KEY, label TEXT UNIQUE, n INT NOT NULL); ')
            read = ('SELECT * FROM entries ORDER BY k; '
                    'SELECT type,name,sql FROM sqlite_schema ORDER BY name; PRAGMA integrity_check;')
            for fields in ('k,label', 'k,n'):
                for name in ('label', 'caption', 'a'):
                    setup = ddl + f'CREATE VIEW current AS SELECT {fields} FROM entries WHERE n>1;'
                    yield f'{width}-{mode}-rename-{fields}-{name}', [
                        compare.Step(setup),
                        compare.Step(settings+'ALTER TABLE entries RENAME COLUMN label TO title;'),
                        compare.Step(settings+'ALTER TABLE entries ADD COLUMN extra INT DEFAULT 9;'),
                        compare.Step(settings+f'ALTER TABLE entries RENAME COLUMN title TO {name};'),
                        compare.Step(read+'SELECT * FROM current;')]
            for count in (3, 6, 9):
                for descending in (True, False):
                    order = 'DESC' if descending else 'ASC'
                    data = ','.join(f"({k-4},'row-{k}',{k})" for k in range(1, count+1))
                    setup = (ddl + f'INSERT INTO entries VALUES {data}; ' +
                             f'CREATE INDEX included ON entries(n {order}, label) WHERE n>{count//2};')
                    flip = settings + f'BEGIN; UPDATE entries SET n={count+1}-n; COMMIT;'
                    yield f'{width}-{mode}-membership-{count}-{order}', [
                        compare.Step(setup), compare.Step(flip), compare.Step(read),
                        compare.Step(settings+'REINDEX included;'), compare.Step(read)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-rewrites', histories(), 'schema-rewrites.json'))
