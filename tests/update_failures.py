#!/usr/bin/env python3
"""Error, rollback and fallback probes for key-range updates.

Usage: python3 update_failures.py SQLITE PREVIEW CANDIDATE REPORT.json
All three engines run the entire history in their own directory.
"""
from pathlib import Path
import tempfile, hashlib, subprocess, json, os, sys
def sha(data):
    return hashlib.sha256(data).hexdigest()

def surface(path,exe,query):
    p=subprocess.run([exe,'case.db'],input=(query+'\n').encode(),capture_output=True,cwd=path,timeout=12)
    out={'status':p.returncode,'out':p.stdout,'err':p.stderr}
    for child in path.iterdir():
        if not child.is_file(): raise ValueError(child)
        out['file/'+child.name]=child.read_bytes()
    return out

def first_diff(want,seen):
    problems={}
    for k in sorted(want.keys()|seen.keys()):
        x=want.get(k)
        y=seen.get(k)
        if x==y:continue
        if not isinstance(x,bytes) or not isinstance(y,bytes):
            problems[k]=[str(len(z))+' bytes' if isinstance(z,bytes) else z for z in (x,y)]
            continue
        i=next((j for j,(a,b) in enumerate(zip(x,y)) if a!=b),min(len(x),len(y)))
        problems[k]=[i,x[i:i+12].hex(),y[i:i+12].hex()]
    return problems

def cases():
    for page in [512,4096]:
        for n in [26,173,1000]:
            def seed(profile):
                values=[]
                for k in range(1,n+1):
                    number=str(37*k%1009)
                    label=f"'item-{k:06d}'"
                    if profile=='mixed':
                        number=['NULL','0','1','-128','127','32767','-32768','8388607','-8388608'][k%9]
                        label=['NULL',"'éß-🩸'", "X'00FF67'", "'a''bc'", "'"+('y'*58)+"'"][k%5]
                    values.append(f"({k},{k%20},{number},{label})")
                return f"PRAGMA page_size={page}; BEGIN; CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT); INSERT INTO t VALUES "+','.join(values)+'; COMMIT;'
            before=seed('dense')
            act='UPDATE t SET points=points+2 WHERE k<=8;'
            check='SELECT k,points,hex(label) FROM t ORDER BY k;PRAGMA integrity_check;'
            tail='SELECT sum(points),count(*) FROM t;'
            for title,sql in [
                ('constraint','BEGIN;'+act+"UPDATE t SET k=2 WHERE k=1;"),
                ('missing','BEGIN;'+act+'UPDATE t SET bad_column=1;'),
                ('unknown','BEGIN;'+act+'SELECT max(no_such_column) FROM t;'),
                ('wrong-arity',act+'SELECT sum(*) FROM t;'),
                ('overflow',act+'UPDATE t SET points=9223372036854775807 WHERE k=2;SELECT sum(points) FROM t;'),
                ('txn',act+'ROLLBACK;'),
                ('alias','BEGIN;'+act+'SELECT max(t.points) total FROM t;ROLLBACK;'),
                ('indexed',act+'CREATE INDEX k1 ON t(points);SELECT count(*) FROM t WHERE points>3;'),
                ('delta','BEGIN;'+act+'DELETE FROM t WHERE k=2;UPDATE t SET points=37 WHERE k<=7;COMMIT;'+tail),
                ('rewind','BEGIN;'+act+'SAVEPOINT p;UPDATE t SET points=99 WHERE k=3;ROLLBACK TO p;'+tail+'RELEASE p;COMMIT;'),
                ('aggregate','BEGIN;'+act+'SELECT count(DISTINCT label),sum(points+5) FROM t;COMMIT;'),
                ('conflict',act+'BEGIN;UPDATE OR ROLLBACK t SET k=2 WHERE k=1;'),
                ('replace',act+'BEGIN;UPDATE OR REPLACE t SET k=2 WHERE k=1;COMMIT;'),
                ('read-only','PRAGMA query_only=ON;'+act),
                ('lost',act+'UPDATE t SET points=3 WHERE k IN (SELECT k FROM t WHERE bucket=1);'+tail),
                ('no-from',act+'SELECT count(*);'),
            ]:
                yield f'{page}-{n}-{title}',[before,sql,check,tail]

def main():
    ref,base,trial,path=map(lambda x:Path(x).resolve(),sys.argv[1:])
    os.environ.update(LC_ALL='C',TZ='UTC')
    engines={'oracle':ref,'preview':base,'candidate':trial}
    report={'sha256':{k:sha(x.read_bytes()) for k,x in engines.items()},'histories':[]}
    assert report['sha256']['oracle']=='cff8823697f67068f11eb2ca988a875c3c3b839895f6ac35635df0f7a14f8072'
    assert report['sha256']['preview']=='889abe3e803c1d62c4f64bb0248b0019e9b907ffec8b744bf2b1df4357c7689d'
    for name,history in cases():
        record={'name':name,'steps':[]}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for k in engines:(root/k).mkdir()
            for query in history:
                v={k:surface(root/k,exe,query) for k,exe in engines.items()}
                target=v['oracle']
                if name.endswith('-overflow') and len(record['steps'])==3:
                    assert target['status']==1 and b'integer overflow' in target['err']
                elif len(record['steps'])!=1 and (target['status']!=0 or target['err']):raise RuntimeError((name,target['err'][:180]))
                st={'sql':sha(query.encode()),'digests':{k:{n:sha(b) if isinstance(b,bytes) else b for n,b in r.items()} for k,r in v.items()}}
                for k in ('preview','candidate'):st[k]=first_diff(target,v[k])
                if v['preview']!=v['candidate']:st['changed']=first_diff(v['preview'],v['candidate'])
                record['steps'].append(st)
        report['histories'].append(record)
    h=report['histories']
    report['errors']=sum(r['steps'][1]['digests']['oracle']['status']!=0 for r in h)
    report['cases']=len(h)
    report['steps']=sum(len(s['steps']) for s in h)
    for p in ['preview','candidate']:
        report[p]={'histories':sum(all(not s[p] for s in r['steps']) for r in h),
                   'steps':sum(not s[p] for r in h for s in r['steps'])}
    report['changed']=sum('changed' in s for r in h for s in r['steps'])
    report['regressions']=sum(bool(s['candidate']) and not s['preview'] for r in h for s in r['steps'])
    path.write_text(json.dumps(report,indent=1)+'\n')
    print({k:v for k,v in report.items() if k not in ('sha256','histories')})
    if report['regressions'] or report['errors']!=48:raise SystemExit(1)
if __name__=='__main__':main()
