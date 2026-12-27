#!/usr/bin/env python3
"""Replay deterministic, randomized insert histories and compare raw outputs on every restart."""
import argparse
import hashlib
import json
import os
import random
import subprocess
import tempfile
from pathlib import Path

STATUS = "SELECT changes(),total_changes(),last_insert_rowid();"
READ = "SELECT count(*),min(k),max(k),sum(length(v)) FROM t;PRAGMA page_count;PRAGMA freelist_count;PRAGMA integrity_check;"


def cases(seed):
    for i, size in enumerate((512, 1024, 2048, 4096, 8192, 65536)):
        for mode in ('OFF','ON','FAST'):
            rng = random.Random(seed + i)
            base = f'{size}-{mode}'
            setting = f'PRAGMA secure_delete={mode};'
            setup = f'PRAGMA page_size={size};CREATE TABLE t(k INTEGER PRIMARY KEY, v BLOB NOT NULL, x TEXT);'
            def row(k, n=None):
                if n is None:
                    n = rng.randint(size//12,size//3)
                return f"INSERT INTO t VALUES({k},zeroblob({n}),'x{rng.randrange(100)}');"
            def many(k,count):
                return ''.join(row(j) for j in range(k,k+count))
            def scenario(kind,steps):
                return f'{base}-{kind}',[setting + sql for sql in steps]
            first = (-1000,117,16377,2147483640,72057594037927930,113)[i]
            yield scenario('edge',[
                setup+'BEGIN;'+many(first,5)+'COMMIT;'+STATUS,
                'BEGIN;'+many(first+5,7)+'COMMIT;'+STATUS,
                row(first+12)+STATUS+READ,
                'BEGIN;'+many(first+13,17)+'COMMIT;'+STATUS+READ,
                row(first+30)+STATUS+READ])
            yield scenario('nested',[
                setup+row(1),
                'BEGIN;'+many(2,5)+'SAVEPOINT a;'+many(7,4)+'SAVEPOINT b;'+many(11,7)
                +'ROLLBACK TO b;'+STATUS+'RELEASE b;'+many(11,2)+'ROLLBACK TO a;RELEASE a;COMMIT;'+STATUS+READ,
                'SAVEPOINT s;'+many(7,11)+'SAVEPOINT s;'+many(18,3)+'ROLLBACK TO s;RELEASE s;RELEASE s;'+STATUS+READ,
                'BEGIN;'+many(18,8)+'ROLLBACK;'+STATUS+READ,
                row(18)+STATUS+READ])
            # Leave a gap with live cells on either side. An insert too wide
            # for the hole eventually has to defragment or split the leaf.
            small=size//10
            yield scenario('fragment',[
                setup+'BEGIN;'+''.join(row(k,small) for k in range(1,8))+'COMMIT;',
                'DELETE FROM t WHERE k=3;'+row(8,small//2)+READ,
                row(9,size//4)+READ, row(10,size//4)+READ,
                'BEGIN;'+many(11,5)+'COMMIT;'+STATUS+READ])
            # Delete from the last child of an already split root, reuse a
            # slightly smaller hole and force the next separator.
            fixed=lambda k,n:f"INSERT INTO t VALUES({k},zeroblob({n}),'same');"
            yield scenario('child',[
                setup+'BEGIN;'+''.join(fixed(k,small) for k in range(1,17))+'COMMIT;',
                'DELETE FROM t WHERE k=13;'+READ,
                fixed(17,small-rng.randint(1,3))+READ,
                fixed(18,size//3)+READ,
                'BEGIN;'+many(19,5)+'COMMIT;'+STATUS+READ])
            # Three separated holes require a different compaction order
            # than one contiguous gap.
            shard=size//18
            yield scenario('compact',[
                setup+'BEGIN;'+''.join(fixed(k,shard) for k in range(1,13))+'COMMIT;',
                'DELETE FROM t WHERE k IN (2,5,8);'+STATUS+READ,
                fixed(13,size//3)+READ,
                fixed(14,size//3)+STATUS+READ])
            yield scenario('resize',[
                setup+'BEGIN;'+''.join(fixed(k,small) for k in range(1,8))+'COMMIT;',
                f'UPDATE t SET v=zeroblob({small//2}) WHERE k=4;'+READ,
                fixed(8,small//3)+READ,
                fixed(9,size//3)+READ,
                fixed(10,size//3)+READ])
            yield scenario('reject',[
                setup+row(1)+row(2),
                row(2)+STATUS,
                'INSERT INTO t(k,v) VALUES(3,NULL);'+STATUS,
                'PRAGMA query_only=ON;'+row(3)+STATUS,
                'BEGIN;'+many(3,8)+row(1)+'ROLLBACK;'+STATUS+READ,
                row(3)+STATUS+READ])
            yield scenario('limit',[
                setup+row(1,size//2),
                'PRAGMA max_page_count=3;BEGIN;'+row(2,size//2),
                READ+'PRAGMA max_page_count=4;'+row(2,size//2)+STATUS,
                'PRAGMA max_page_count=4;'+row(3,size//2),
                row(3,size//2)+STATUS+READ])


def run(exe,cwd,sql):
    p = subprocess.run([exe,'data.db'],cwd=cwd,input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return dict(exit=p.returncode,stdout=p.stdout,stderr=p.stderr,
                files={x.name:x.read_bytes() for x in cwd.iterdir() if x.is_file()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle',type=Path)
    parser.add_argument('engine',type=Path)
    parser.add_argument('report',type=Path,nargs='?')
    parser.add_argument('--seed',type=int,default=20191)
    parser.add_argument('--case',default='')
    args = parser.parse_args()
    os.environ.update(TZ='UTC',LC_ALL='C')
    exes = [x.resolve() for x in (args.oracle,args.engine)]
    failures = []
    matched = dict(exit=0,stdout=0,stderr=0,files=0,integrity=0)
    total = traces = passed = errors = 0
    for name,steps in cases(args.seed):
        if args.case not in name:
            continue
        traces += 1
        previous = len(failures)
        with tempfile.TemporaryDirectory() as work:
            dirs = [Path(work)/x for x in ('oracle','blood')]
            for d in dirs:d.mkdir()
            for j,sql in enumerate(steps,1):
                total += 1
                a,b = [run(exe,d,sql) for exe,d in zip(exes,dirs)]
                errors += int(a['exit']!=0)
                bad = {}
                for key in ('exit','stdout','stderr','files'):
                    if a[key]==b[key]:
                        matched[key] += 1
                    elif key!='files':
                        bad[key] = [repr(v[key])[:160] for v in (a,b)]
                    else:
                        for f in sorted(set(a[key])|set(b[key])):
                            x,y = a[key].get(f),b[key].get(f)
                            if x==y:continue
                            if x is None or y is None:
                                bad[f]='presence'
                                continue
                            at = next((p for p,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y)))
                            bad[f] = [len(x),len(y),at,x[at:at+6].hex(),y[at:at+6].hex()]
                check = run(exes[0],dirs[1],'PRAGMA integrity_check;')
                if check['exit']==0 and check['stdout']==b'ok\n' and check['stderr']==b'':
                    matched['integrity'] += 1
                else:
                    bad['integrity']=repr(check['stdout'])[:120]
                if bad:
                    failures.append(dict(name=name,step=j,sql=sql[:180],difference=bad))
                    if len(failures)<=8:print(name,j,bad,flush=True)
        passed += int(len(failures)==previous)
    if not traces:parser.error('no matching cases')
    print(f'{passed}/{traces} histories, {total-len(failures)}/{total} exact steps, {errors} reference errors, {matched}')
    result = dict(seed=args.seed,passed=passed,traces=traces,exact=total-len(failures),total=total,matched=matched,
                  errors=errors,failures=failures,sha256=[hashlib.sha256(e.read_bytes()).hexdigest() for e in exes])
    if args.report:args.report.write_text(json.dumps(result,indent=2)+'\n')
    return int(bool(failures))


if __name__=='__main__':
    raise SystemExit(main())
