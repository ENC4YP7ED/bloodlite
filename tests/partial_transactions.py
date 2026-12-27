"""Compare statement order, partial-index leaf edits and savepoint rollback across restarts."""
import sys

import compare
import reopen_check


def histories(width=1024, mode='OFF'):
    ddl=f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; CREATE TABLE queue(k INTEGER PRIMARY KEY, title TEXT NOT NULL, score INT, active INT, comment TEXT);'
    rows=','.join(f"({k},'{'x'*(k%5+1)}',{(k*7)%11},{int(k%3!=0)},'n{k}')" for k in range(-5,12))
    check='SELECT * FROM queue ORDER BY k;PRAGMA integrity_check;'
    ops=[
      ('range','DELETE FROM queue WHERE active=1 AND score>=4;'),
      ('reverse','DELETE FROM queue WHERE score>=4 AND active=1;'),
      ('other','DELETE FROM queue WHERE active=1 AND length(title)>1;'),
      ('between','DELETE FROM queue WHERE active=1 AND score BETWEEN 1 AND 7;'),
      ('parenthesized','DELETE FROM queue WHERE (active=1);'),
      ('alias','DELETE FROM queue AS a WHERE a.active=1;'),
      ('alias2','DELETE FROM queue AS a WHERE active=1;'),
      ('pk','DELETE FROM queue WHERE active=1 AND k<=6;'),
      ('compare','DELETE FROM queue WHERE 1=active;'),
      ('return','DELETE FROM queue WHERE active=1 RETURNING k,title;'),
      ('move','UPDATE queue SET k=k+100 WHERE score>=3;'),
      ('copy',"UPDATE queue SET comment='copied' WHERE active=1;"),
      ('scoreup','UPDATE queue SET score=score+4 WHERE active=1;'),
      ('retitle',"UPDATE queue SET title='ab' WHERE active=1;"),
      ('deactivate','UPDATE queue SET active=0 WHERE active=1;'),
      ('mix',"UPDATE queue SET score=score+3 WHERE active=1;DELETE FROM queue WHERE active=1 AND score>6;"),
      ('move-delete',"UPDATE queue SET k=k+100 WHERE active=1;DELETE FROM queue WHERE active=1 AND score>4;"),
      ('delete2','DELETE FROM queue WHERE active=1 AND score<3; DELETE FROM queue WHERE active=1;'),
      ('update2','UPDATE queue SET active=1-active; UPDATE queue SET score=-score WHERE active=1;'),
      ('nested','SAVEPOINT two; DELETE FROM queue WHERE active=1; ROLLBACK TO two; RELEASE two; DELETE FROM queue WHERE active=1 AND score>4;'),
      ('rollback','DELETE FROM queue WHERE active=1 AND score>=4; ROLLBACK TO one;'),
      ('rollback-reset','UPDATE queue SET active=1-active; ROLLBACK TO one; DELETE FROM queue WHERE active=1 AND score>3;'),
      ('rollback-full','DELETE FROM queue WHERE active=1; ROLLBACK; BEGIN; SAVEPOINT one; UPDATE queue SET score=score+4 WHERE active=1;'),
      ('identity','UPDATE queue SET comment=comment WHERE active=1;'),
      ('copy-filter',"UPDATE queue SET comment='new value' WHERE active=1 AND score>=2;"),
      ('copy-equal',"UPDATE queue SET comment='!!!' WHERE active=1;"),
    ]
    for kind,key in [('desc','score DESC,title COLLATE NOCASE'),('asc','title ASC,score'),('expr','lower(title),score')]:
        setup=ddl+'INSERT INTO queue VALUES '+rows+f';CREATE INDEX pending ON queue({key}) WHERE active=1;'
        for name,op in ops:
            q=f'PRAGMA secure_delete={mode};BEGIN; SAVEPOINT one; '+op+' RELEASE one; COMMIT;'
            yield f'{width}-{mode}-{kind}-{name}',[compare.Step(setup),compare.Step(q),compare.Step(check)]

def cases(scan_only=False):
    for width,mode in ((512,'OFF'),(1024,'OFF'),(1024,'FAST'),(4096,'ON')):
        for name,steps in histories(width,mode):
            # The full run retains the independent index-key rewrite probe.
            if scan_only and name.endswith('-update2'):
                continue
            yield name,steps


if __name__ == '__main__':
    scan_only = sys.argv[-1] == '--scan-only'
    if scan_only:
        sys.argv.pop()
    title = 'partial-scan-transactions' if scan_only else 'partial-transactions'
    raise SystemExit(reopen_check.main(title,cases(scan_only),title+'.json'))
