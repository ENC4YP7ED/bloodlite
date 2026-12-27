"""Exercise same-size overwrites beside growing WITHOUT ROWID records."""
from compare import Step
import reopen_check


def stdin(sql):
    return Step(sql+'\n', stdin=True)


def histories():
    for width, n in ((512,12),(1024,23),(4096,42),(65536,30)):
        for kind, primary in (('simple','PRIMARY KEY(k)'),
                              ('reverse','PRIMARY KEY(k DESC)'),
                              ('composite','PRIMARY KEY(g,k)')):
            # Adjacent tiny integers 0 and 1 expand when rewritten. The following
            # equal-sized payload must retain its old slot even next to freeblocks.
            rows = ','.join(f"({k},{k%4},{k%5},{k+32},'a{k:04d}')" for k in range(1,n+1))
            table = (f'PRAGMA page_size={width};'
                     f'CREATE TABLE t(k INT,g INT,b INT,p INT,x TEXT,{primary}) WITHOUT ROWID;'
                     f'INSERT INTO t VALUES {rows};')
            reopen = stdin('SELECT k,g,b,p,x FROM t ORDER BY k;PRAGMA integrity_check;')
            for tag, setup, body in (
                ('grow', '', 'UPDATE t SET b=9;'),
                ('shrink', '', 'UPDATE t SET b=1;'),
                ('subset', '', 'UPDATE t SET b=12,p=p-1 WHERE k>=3;'),
                ('indexed', 'CREATE INDEX ix ON t(x);','UPDATE t SET b=13 WHERE k>1;'),
                ('repeated', '', 'UPDATE t SET b=13; UPDATE t SET p=37 WHERE k>=4;'),
                ('fragmented', '', "UPDATE t SET x=x||'aaa' WHERE k=3; UPDATE t SET p=p-3;"),
                ('after', 'CREATE TRIGGER tr AFTER UPDATE ON t BEGIN UPDATE t SET b=12 WHERE k=NEW.k; END;',
                 'UPDATE t SET p=p+1 WHERE k>=3;'),
                ('after-of', 'CREATE TRIGGER tr AFTER UPDATE OF p ON t WHEN NEW.k>2 BEGIN UPDATE t SET b=14 WHERE k=NEW.k; END;',
                 'UPDATE t SET p=p-1;'),
                ('after-shadow', 'CREATE TRIGGER tr AFTER UPDATE OF b ON t BEGIN UPDATE t SET p=54 WHERE k=NEW.k; END;',
                 'UPDATE t SET b=15;'),
                ('double', 'CREATE TRIGGER tr AFTER UPDATE OF p ON t BEGIN UPDATE t SET b=12 WHERE k=NEW.k; UPDATE t SET b=2 WHERE k=NEW.k; END;',
                 'UPDATE t SET p=p-1 WHERE k>1;'),
                ('flip', 'CREATE TRIGGER tr AFTER UPDATE OF b ON t BEGIN UPDATE t SET b=OLD.b WHERE k=NEW.k; END;',
                 'UPDATE t SET b=12;'),
                ('after-rollback', 'CREATE TRIGGER tr AFTER UPDATE OF p ON t BEGIN UPDATE t SET b=12 WHERE k=NEW.k; END;',
                 'SAVEPOINT s;UPDATE t SET p=p-1;ROLLBACK TO s;RELEASE s;UPDATE t SET p=p+1;'),
                ('secure', 'CREATE TRIGGER tr AFTER UPDATE OF p ON t BEGIN UPDATE t SET b=12 WHERE k=NEW.k; END;',
                 'PRAGMA secure_delete=ON; UPDATE t SET p=p+1;'),
                ('rollback', '', 'SAVEPOINT s;UPDATE t SET b=15;ROLLBACK TO s;RELEASE s;UPDATE t SET p=p-1;'),
                ('same', '', 'UPDATE t SET b=b;'),
                ('moved-key', '', 'UPDATE t SET k=k+1000,b=12 WHERE k=3;'),
            ):
                change = stdin('BEGIN;'+body+'COMMIT;SELECT sum(p),sum(b),changes(),total_changes() FROM t;')
                yield f'{width}-{kind}-{tag}', [stdin(table+setup), change, reopen]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('primary-overwrites',histories(),'primary-overwrites.json'))
