"""CLI state and closed images only. This does not test live journal files."""
import compare
import reopen_check


def cases():
    seed="PRAGMA journal_mode=WAL;CREATE TABLE t(x);INSERT INTO t VALUES(1);"
    for mode in ('PASSIVE','FULL','RESTART','TRUNCATE'):
        check='PRAGMA wal_checkpoint('+mode+');'
        for auto in (0,1,2,3,7):
            for trans in (False,True):
                body="INSERT INTO t VALUES(2);INSERT INTO t VALUES(3);"
                if trans:body='BEGIN;'+body+'COMMIT;'
                sql='PRAGMA wal_autocheckpoint='+str(auto)+';'+seed+body+check+check+'INSERT INTO t VALUES(4);'+check
                yield f'wal-{mode}-{auto}-{int(trans)}',[compare.Step(sql,('-header',)),compare.Step("SELECT * FROM t;PRAGMA journal_mode;PRAGMA wal_checkpoint;")]
    for j,end in enumerate(["BEGIN;\nPRAGMA journal_mode=delete;\nROLLBACK;", "BEGIN;\nPRAGMA wal_checkpoint;\nCOMMIT;",
                             "BEGIN; INSERT INTO t VALUES(5);\nPRAGMA wal_checkpoint;\nROLLBACK;",
                             "BEGIN; SAVEPOINT x; INSERT INTO t VALUES(5); ROLLBACK TO x; COMMIT; PRAGMA wal_checkpoint;",
                             "PRAGMA wal_checkpoint; PRAGMA journal_mode=delete; PRAGMA wal_checkpoint;",
                             "PRAGMA wal_checkpoint; PRAGMA journal_mode=delete; PRAGMA journal_mode=wal; PRAGMA wal_checkpoint;",
                             "PRAGMA wal_checkpoint(bad); PRAGMA wal_checkpoint(RESTART);",
                             ".mode csv\n.headers on\n.separator XX\nPRAGMA wal_checkpoint;"]):
        yield f'wal-controls-{j}',[compare.Step(seed+'\n'+end+'\n',stdin=True),compare.Step("SELECT * FROM t;PRAGMA journal_mode;")]

if __name__=="__main__":
    raise SystemExit(reopen_check.main('checkpoint',cases(),'checkpoint_compare-results.json'))
