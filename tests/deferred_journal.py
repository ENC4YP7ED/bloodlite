"""Cross-check delayed rowid cache materialization, rollback, and reopen."""
import rollback_ranges as checks


def cases():
    status='SELECT changes(),total_changes();'
    read='SELECT count(*),min(k),max(k),sum(points) FROM t;'
    for width,n in ((512,120),(1024,330),(4096,1000)):
        values=','.join(f"({i*3},{i},'r {i}')" for i in range(1,n+1))
        seed=(f'PRAGMA page_size={width};'
              'CREATE TABLE t(k INTEGER PRIMARY KEY,points INTEGER NOT NULL,name TEXT);'
              f'INSERT INTO t VALUES{values};')
        for where in ('k<=15',f'k>{(n-5)*3}',f'k={n//2*3}','k=17'):
            delete='DELETE FROM t WHERE '+where+';'
            begin='BEGIN;'+delete
            steps={
                'restore': [begin+'ROLLBACK;'+status+read, read],
                'implicit': [begin, read],
                'release': [begin+'SAVEPOINT p;DELETE FROM t WHERE k=30;ROLLBACK TO p;RELEASE p;ROLLBACK;'+status+read,read],
                'observe': [begin+'SELECT count(*) FROM t;ROLLBACK;'+read,read],
                'repeat': [begin+delete+'ROLLBACK;'+status+read,read],
                'commit': [begin+'COMMIT;'+status+read,read],
                'second-tx': [begin+'ROLLBACK;BEGIN;'+delete+'COMMIT;'+status+read,read],
                'update': ['BEGIN;UPDATE t SET points=points+1 WHERE '+where+';COMMIT;'+status+read,read],
                'abort': [begin+'ROLLBACK TO unknown;',read],
            }
            for tag,scripts in steps.items():
                yield f'{tag}-{width}-{where}',seed,scripts


    # Exercise short signed serial integers, transitions to larger tags,
    # multi-byte text lengths and reusing buffers across unequal records.
    nums=(-8388609,-32769,-32768,-129,-128,-127,-1,0,1,2,127,128,255,256,32767,32768,8388608)
    for count in (12,64,129):
        label='x'*count
        values=','.join(f"({i},{num},'{label}')" for i,num in enumerate(nums,1))
        seed=("CREATE TABLE t(k INTEGER PRIMARY KEY,points INTEGER NOT NULL,name TEXT);"
              f'INSERT INTO t VALUES{values};')
        for change in (-1,1):
            script=f'BEGIN;UPDATE t SET points=points+({change}) WHERE k>0;'
            show='SELECT k,points,length(name) FROM t ORDER BY k;'
            yield f'signed-{count}-{change}',seed,[show,script+'ROLLBACK;'+show,script+'COMMIT;'+show,show]


if __name__=='__main__':
    checks.cases=cases
    raise SystemExit(checks.main())
