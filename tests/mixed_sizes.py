#!/usr/bin/env python3
"""Exercise mixed transactions, cell sizes, quoted table names and reopen."""
import sys, tempfile, subprocess, hashlib, json, os
from pathlib import Path
from itertools import product

def digest(data):
    return hashlib.sha256(data).hexdigest()

def scripts(size, start, length):
    n=size*5//(length+10)
    name = '"maß"' if start==0 else '"select"'
    yield f'PRAGMA page_size={size}; CREATE TABLE {name}(k INTEGER PRIMARY KEY, v TEXT, n INTEGER);\n'
    values=[f"({start+i},'{'x'*length}',{i%131})" for i in range(n)]
    yield f'BEGIN;INSERT INTO {name} VALUES '+','.join(values)+';COMMIT;\n'
    summary=f'SELECT count(*),sum(n),min(k),max(k),sum(length(v)) FROM {name};'
    yield f"""BEGIN;
UPDATE {name} SET n=n+1 WHERE k<={start+n//8};
{summary}
DELETE FROM {name} WHERE k<={start+n//10};
{summary}
ROLLBACK;
{summary}
SELECT changes(),total_changes();
"""
    yield f"""BEGIN;
UPDATE {name} SET n=n+1 WHERE k<={start+n//7};
SAVEPOINT r;
UPDATE {name} SET v='é' WHERE k={start+n//3};
{summary}
ROLLBACK TO r;
RELEASE r;
COMMIT;
{summary}
"""
    yield f"""BEGIN;
INSERT INTO {name} VALUES({start+n},'x',127);
INSERT INTO {name} VALUES({start+n+1},'x',128);
ROLLBACK;
{summary}
.dump
"""
    yield summary+'\nPRAGMA integrity_check;\n'

def run(exe,cwd,sql):
    p=subprocess.run([exe,'test.db'],input=sql.encode(),capture_output=True,timeout=12,cwd=cwd)
    return dict(exit=p.returncode,stdout=p.stdout,stderr=p.stderr,files={q.name:q.read_bytes() for q in sorted(cwd.iterdir())})

def desc(v):
    if isinstance(v,bytes):return {'length':len(v),'sha256':digest(v)}
    if isinstance(v,dict):return {k:desc(x) for k,x in v.items()}
    return v

def main():
    os.environ.update(TZ='UTC',LC_ALL='C')
    ref,engine,report=map(lambda s:Path(s).resolve(),sys.argv[1:])
    if not subprocess.check_output([ref,':memory:','select sqlite_version();']).startswith(b'3.55.0'):raise RuntimeError('wrong oracle')
    results=dict(reference=digest(ref.read_bytes()),subject=digest(engine.read_bytes()),checks=[],failures=[])
    for flavor in product((512,1024,2048,4096,8192),(-101,0,123,128),(2,3,4,5,8,14,18,25,57,58,66)):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/s for s in ('oracle','candidate'))
            a.mkdir()
            b.mkdir()
            for step,sql in enumerate(scripts(*flavor)):
                left,right=run(ref,a,sql),run(engine,b,sql)
                if left['exit'] or left['stderr']:raise AssertionError(left['stderr'][:128])
                diffs=[k for k in left if left[k]!=right[k]]
                results['checks'].append(dict(config=flavor,step=step,sql=digest(sql.encode()),expected=desc(left),diff=diffs))
                if diffs:
                    results['failures'].append(dict(config=flavor,step=step,actual=desc(right),diff=diffs))
    report.write_text(json.dumps(results,indent=2)+'\n')
    print(len(results['checks']),'steps,',len(results['failures']),'mismatches')
    for f in results['failures'][:8]:print(f['config'],f['step'],f['diff'])
    return int(bool(results['failures']))
if __name__=='__main__':sys.exit(main())
