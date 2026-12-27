"""Reopen after deferred rowid restores, including extra reads and repeated cycles."""
import rollback_ranges


def cases():
    for width,n in ((512,120),(1024,180),(4096,1000),(8192,1450)):
        rows=','.join(f"({k},{k*37%1009},'record-{k:06}',x'ff00')" for k in range(1,n+1))
        seed=f'PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY, score INTEGER, name TEXT, data BLOB);INSERT INTO t VALUES '+rows+';'
        status='SELECT changes(),total_changes(),last_insert_rowid();'
        count='SELECT count(*) FROM t;'
        read='SELECT count(*),sum(score),max(k),min(name) FROM t; PRAGMA integrity_check;'
        for pred in ('k=7','k<=4',f'k={n//2}',f'k={n-1}'):
            remove=f'DELETE FROM t WHERE {pred};'
            restore='BEGIN;'+remove+count+'ROLLBACK;'+count
            for tag,queries in (
                ('repeat', [restore*3+status+read,read]),
                ('point', [restore+f"SELECT k,score,name,hex(data) FROM t WHERE {pred};",read]),
                ('commit', [restore+'BEGIN;'+remove+'COMMIT;'+status+read,read]),
                ('checkout', [restore+'BEGIN;'+remove+'SAVEPOINT more;ROLLBACK TO more;RELEASE more;ROLLBACK;'+read,read]),
            ):
                yield f'{width}-{pred}-{tag}', seed,queries


if __name__=='__main__':
    rollback_ranges.cases=cases
    raise SystemExit(rollback_ranges.main())
