#!/usr/bin/env python3
"""Catalog changes after a previously promoted table has been updated.

Usage: python3 branch_gap.py SQLITE PREVIEW CANDIDATE REPORT.json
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
    for page in [512,1024,4096,8192]:
        for secure in ('OFF','ON','FAST'):
            for n in (16, page//17+3, page//6+3):
                values=','.join(f"({k},{37*k%1009},'label-{k:05d}')" for k in range(1,n+1))
                seed=f"PRAGMA page_size={page};PRAGMA secure_delete={secure}; BEGIN;CREATE TABLE t(k INTEGER PRIMARY KEY,score INTEGER,label TEXT);INSERT INTO t VALUES {values}; COMMIT;"
                start=f'PRAGMA secure_delete={secure};'
                act='UPDATE t SET score=score+2 WHERE k<=8;'
                scan='SELECT k,score,label FROM t ORDER BY k; PRAGMA integrity_check;'
                for title,sql in [
                   ('index','CREATE INDEX ix ON t(score);'),
                   ('view','CREATE VIEW v AS SELECT * FROM t;'),
                   ('trigger','CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1; END;'),
                   ('rename','ALTER TABLE t RENAME TO tmp;ALTER TABLE tmp RENAME TO t;'),
                   ('rename-column','ALTER TABLE t RENAME COLUMN score TO pts;ALTER TABLE t RENAME COLUMN pts TO score;'),
                   ('drop','CREATE INDEX ix ON t(score);DROP INDEX ix;')]:
                    yield f'{page}-{secure}-{n}-{title}',[seed,start+act,start+sql,scan]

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
    if report['regressions']:raise SystemExit(1)
if __name__=='__main__':main()
