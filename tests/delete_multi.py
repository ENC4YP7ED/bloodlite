"""Ordinary and rowidless compound primary keys under several local indexes."""
import compare
import reopen_check


def histories(width,mode):
    layouts = [
        ('text','code TEXT PRIMARY KEY, bucket TEXT, rating INT, active INT, body TEXT)'),
        ('nocase','code TEXT COLLATE NOCASE PRIMARY KEY DESC, bucket TEXT, rating INT, active INT, body TEXT)'),
        ('compound','code TEXT,bucket TEXT,rating INT,active INT,body TEXT,PRIMARY KEY(bucket DESC,code))'),
        ('without','code TEXT,bucket TEXT,rating INT,active INT,body TEXT,PRIMARY KEY(bucket DESC,code)) WITHOUT ROWID'),
    ]
    configurations = [
        ('first', 'CREATE INDEX ranking ON t(rating DESC,code);'),
        ('two', 'CREATE INDEX ranking ON t(rating DESC,code); CREATE INDEX alphabet ON t(bucket,code DESC);'),
        ('partial', 'CREATE INDEX ranking ON t(rating DESC,code) WHERE active=1; CREATE INDEX alphabet ON t(bucket,code DESC);'),
    ]
    cases = [
        ('descending','DELETE FROM t WHERE score<4;'),
        ('between','DELETE FROM t WHERE score BETWEEN 1 AND 4;'),
        ('mixed','DELETE FROM t WHERE score>2 AND active=0;'),
        ('predicate','DELETE FROM t WHERE active=1 AND score>0;'),
        ('letters',"DELETE FROM t WHERE bucket<'d';"),
        ('code',"DELETE FROM t WHERE code>='q05';"),
        ('mod','DELETE FROM t WHERE score%2=0;'),
        ('savepoint',"SAVEPOINT stage; DELETE FROM t WHERE score<3; ROLLBACK TO stage; DELETE FROM t WHERE score>=3; RELEASE stage;"),
        ('prior-update',"UPDATE t SET body='expanded once' WHERE code='q04'; DELETE FROM t WHERE score>=3;"),
        ('update-text',"UPDATE t SET body='longer text' WHERE score>=4;"),
        ('update-key','UPDATE t SET score=score+4 WHERE score<4;'),
        ('single',"DELETE FROM t WHERE code='q04';"),
    ]
    seq=[7,2,9,10,3,6,13,12,4,11,1,5,8]
    rows=','.join(f"('q{k:02}','{chr(97+k%5)}',{k%7},{k%2},'abc{k}')" for k in seq)
    for label,definition in layouts:
        for index,ddl in configurations:
            setup=f'PRAGMA page_size={width}; PRAGMA secure_delete={mode}; CREATE TABLE t('+definition+'; INSERT INTO t VALUES '+rows+'; '+ddl
            if width==4096:
                setup+="CREATE TABLE pad(s TEXT DEFAULT '"+"p"*(width-156)+"');"
            change='ALTER TABLE t RENAME COLUMN rating TO score;'
            if width==512:
                change+="ALTER TABLE t ADD COLUMN extra TEXT DEFAULT 'zzz';"
            check='SELECT * FROM t ORDER BY code; PRAGMA integrity_check;'
            for test,op in cases:
                if width!=1024 and test not in ('descending','predicate','letters','code','savepoint','update-text'):
                    continue
                statement=f'PRAGMA secure_delete={mode};'+op
                yield f'{width}-{mode}-{label}-{index}-{test}',[compare.Step(q) for q in (setup,change,statement,check)]


def cases():
    for width,mode in ((1024,'OFF'),(512,'FAST'),(4096,'ON')):
        yield from histories(width,mode)


if __name__=='__main__':
    raise SystemExit(reopen_check.main('delete-multi',cases(),'delete-multi.json'))

