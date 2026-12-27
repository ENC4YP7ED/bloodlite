"""Check schema-page growth on RENAME COLUMN with dependent objects."""
from compare import Step
import reopen_check


SEED = """PRAGMA page_size=512;CREATE TABLE stock(id INTEGER PRIMARY KEY, label TEXT UNIQUE, n INT NOT NULL);
CREATE TABLE changeset(id INT,before INT,after INT);

CREATE VIEW available AS SELECT id,label,n FROM stock WHERE n>1;
CREATE TRIGGER watch AFTER UPDATE OF n ON stock WHEN new.n!=old.n BEGIN
INSERT INTO changeset VALUES(old.id,old.n,new.n); END;"""


def stdin(sql):
    return Step(sql+'\n',stdin=True)


def histories():
    for aux in (0,1,4,8):
        prefix = ''.join(f'CREATE TABLE aux{i}(id INTEGER PRIMARY KEY, extra{i} TEXT);\n' for i in range(aux))
        for populated in (False,True):
            rows = "\nINSERT INTO stock VALUES(1,'one',6),(2,'two',2);" if populated else ''
            seed = SEED.replace('CREATE TABLE stock', prefix+'CREATE TABLE stock')+rows
            for field in ('units','quantity','available_units','n2'):
                for mode in ('default','ON'):
                    settings = '' if mode=='default' else 'PRAGMA secure_delete=ON;'
                    rename = f'ALTER TABLE stock RENAME COLUMN n TO {field};'
                    verify = 'SELECT name,sql FROM sqlite_schema ORDER BY rowid;SELECT * FROM available ORDER BY id;PRAGMA integrity_check;'
                    update = (f'UPDATE stock SET {field}={field}+1 WHERE id=1;'
                              'SELECT * FROM changeset ORDER BY id;PRAGMA integrity_check;')
                    label = f'aux{aux}-data{int(populated)}-{field}-{mode}'
                    yield label, [stdin(seed),stdin(settings+rename),stdin(verify),stdin(update)]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('catalog-rename-split',histories(),'catalog-rename-split.json'))
