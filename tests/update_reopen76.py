#!/usr/bin/env python3
"""Raw, independent invocation histories after modifying key ranges.

Usage: python3 update_reopen.py SQLITE PREVIEW CANDIDATE REPORT.json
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
            for shape in ['dense','mixed']:
                before=seed(shape)
                hi=min(n-1,100)
                tail='SELECT count(*),sum(points),max(k) FROM t;'
                scan='SELECT k,points,typeof(label),hex(label) FROM t ORDER BY k; PRAGMA integrity_check;'
                act=f'UPDATE t SET points=points+1 WHERE k<={hi};'
                for title,sql in [
                   ('commit','BEGIN;'+act+'COMMIT; SELECT sum(points) FROM t;'),
                   ('direct',act+'SELECT min(points) FROM t;'),
                   ('savepoint','BEGIN;'+act+'SAVEPOINT p;UPDATE t SET points=NULL WHERE k=3;ROLLBACK TO p; RELEASE p;COMMIT;'+tail),
                   ('rollback','BEGIN;'+act+'SELECT sum(points) FROM t;ROLLBACK;SELECT sum(points) FROM t;'),
                   ('two','BEGIN;'+act+'UPDATE t SET points=points-1 WHERE k<=8;COMMIT;SELECT max(points) FROM t;'),
                   ('empty','BEGIN;UPDATE t SET points=33 WHERE k<0;COMMIT;SELECT changes();'),
                   ('swapped','BEGIN;UPDATE t SET points=bucket,bucket=points WHERE k>=14;COMMIT;'+tail),
                   ('span',f'UPDATE t SET points=-129 WHERE k={hi};SELECT count(*) FROM t;'),
                   ('query','BEGIN;'+act+'SELECT points FROM t WHERE k=4;COMMIT;'+tail),
                   ('recovery','BEGIN;'+act+'ROLLBACK;BEGIN;UPDATE t SET points=71 WHERE k=9;COMMIT;'+tail),
                   ('reuse',act+'SELECT changes(),total_changes();UPDATE t SET points=points+2 WHERE k=7;SELECT changes(),total_changes();'),
                   ('nul','UPDATE t SET points=NULL WHERE k<=10;SELECT sum(points) FROM t;')]:
                    yield f'{page}-{n}-{shape}-{title}',[before,sql,scan,'BEGIN;UPDATE t SET points=11 WHERE k=8;ROLLBACK;'+tail,scan]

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
                if target['status']!=0 or target['err']:raise RuntimeError((name,target['err'][:180]))
                st={'sql':sha(query.encode()),'digests':{k:{n:sha(b) if isinstance(b,bytes) else b for n,b in r.items()} for k,r in v.items()}}
                for k in ('preview','candidate'):st[k]=first_diff(target,v[k])
                if v['preview']!=v['candidate']:st['changed']=first_diff(v['preview'],v['candidate'])
                record['steps'].append(st)
        report['histories'].append(record)
    h=report['histories']
    report['cases']=len(h)
    report['steps']=sum(len(s['steps']) for s in h)
    for p in ['preview','candidate']:
        report[p]={'histories':sum(all(not s[p] for s in r['steps']) for r in h),
                   'steps':sum(not s[p] for r in h for s in r['steps'])}
    report['changed']=sum('changed' in s for r in h for s in r['steps'])
    report['regressions']=sum(bool(s['candidate']) and not s['preview'] for r in h for s in r['steps'])
    path.write_text(json.dumps(report,indent=1)+'\n')
    print({k:v for k,v in report.items() if k not in ('sha256','histories')})
    if report['candidate']['histories']!=len(h):raise SystemExit(1)
if __name__=='__main__':main()
