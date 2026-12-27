#!/usr/bin/env python3
"""Compare cross-page UPDATE histories after a change of serialized record length."""
import argparse, sys, os, json, subprocess, hashlib
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from mixed_restart import run,digest,desc

def history(size,length,n0,mode,delta):
    total=size*5//(length+10)
    text='v'*length
    values=','.join(f"({n0+i},'{text}',{i%131})" for i in range(total))
    prefix=f"PRAGMA secure_delete={mode};"
    inspect="SELECT count(*),sum(n),min(k),max(k),sum(length(v)),sum(length(hex(v))) FROM t;"
    change="SET n=n+1" if delta==0 else f"SET v=v||'{'x'*delta}'"
    yield f"PRAGMA page_size={size};{prefix}CREATE TABLE t(k INTEGER PRIMARY KEY, v TEXT, n INTEGER);BEGIN;INSERT INTO t VALUES {values};COMMIT;{inspect}"
    yield f"""{prefix}BEGIN;
UPDATE t {change} WHERE k<={n0+total//7};
SAVEPOINT nested;
UPDATE t SET v='pending' WHERE k={n0+total//2};
{inspect}
ROLLBACK TO nested;
RELEASE nested;
SELECT changes(),total_changes();
COMMIT;
{inspect}"""
    yield f"""{prefix}BEGIN;
UPDATE t SET n=n*2 WHERE k>={n0+total*3//4};
DELETE FROM t WHERE k={n0+total//2};
{inspect}
ROLLBACK;
{inspect}"""
    yield f"""{prefix}BEGIN;
INSERT OR ABORT INTO t VALUES ({n0},'invalid',0);
ROLLBACK;
{inspect}"""
    yield inspect+"PRAGMA integrity_check;"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('oracle',type=Path)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('report',type=Path)
    parser.add_argument('--size',type=int,nargs='+',default=[512,1024,2048,4096])
    parser.add_argument('--length',type=int,nargs='+',default=[4,18,57,58])
    parser.add_argument('--start',type=int,nargs='+',default=[0,128])
    parser.add_argument('--mode',nargs='+',default=['OFF','ON','FAST'])
    parser.add_argument('--grow',type=int,nargs='+',default=[0,1,12])
    p=parser.parse_args()
    os.environ.update(TZ='UTC',LC_ALL='C')
    a,b=p.oracle.resolve(),p.candidate.resolve()
    if not subprocess.check_output([a,':memory:','SELECT sqlite_version();']).startswith(b'3.55.0'):raise RuntimeError('wrong oracle')
    results=dict(reference=digest(a.read_bytes()),subject=digest(b.read_bytes()),cases=[],failures=[])
    passed=0
    cases=Counter()
    for cfg in product(p.size,p.length,p.start,p.mode,p.grow):
        with TemporaryDirectory() as work:
            old=Path(work)/'oracle'
            new=Path(work)/'candidate'
            old.mkdir()
            new.mkdir()
            steps=[]
            for j,text in enumerate(history(*cfg)):
                q=text+'\n'
                left,right=run(a,old,q),run(b,new,q)
                if (left['exit']!=0)!=(j==3):raise RuntimeError([cfg,j,left['stderr'][:100]])
                diff=[k for k in left if left[k]!=right[k]]
                steps.append(dict(sql=digest(q.encode()),expected=desc(left),diff=diff))
                if not diff:passed+=1
                else:
                    if not any(x['diff'] for x in steps[:-1]):cases[(cfg[3],cfg[4],j)]+=1
                    x,y=left['files']['test.db'],right['files']['test.db']
                    first=next((k for k,(i,h) in enumerate(zip(x,y)) if i!=h),min(len(x),len(y)))
                    results['failures'].append(dict(config=cfg,step=j,fields=diff,first_byte=first,actual=desc(right)))
            results['cases'].append(dict(config=cfg,steps=steps))
    results['passed']=passed
    results['steps']=passed+len(results['failures'])
    p.report.write_text(json.dumps(results,separators=(',',':'))+'\n')
    print(f"{passed}/{results['steps']} exact steps, {len(results['cases'])} histories, {sum(cases.values())} histories with differences")
    if cases:print(sorted(cases.items()))
    return int(bool(results['failures']))
if __name__=='__main__':sys.exit(main())
