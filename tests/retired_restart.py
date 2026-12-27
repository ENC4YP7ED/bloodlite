from retired_leaf_reuse import histories
from pathlib import Path
import tempfile, json,subprocess,sys,hashlib
if len(sys.argv)!=4:
    raise SystemExit("usage: retired_restart.py ORACLE CLI REPORT")
def digest(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def summary(operations):
    return [dict(status=x["status"],stdout=digest(x["stdout"]),stderr=digest(x["stderr"]),image=digest(x["data"])) for x in operations]
def trace(label,cli,steps):
    _,mode,_=label.split('-',2)
    statements=[];operations=[]
    with tempfile.TemporaryDirectory() as work:
        db=Path(work)/'img.db'
        for step in steps:
            if step.startswith('x'):statements.append(step[1:])
            if step=='@':
                statements.append('SELECT count(*),sum(k),sum(v) FROM t')
                if operations:statements.insert(0,'PRAGMA secure_delete='+mode)
                q=subprocess.run([cli,db,';'.join(statements)+';'],capture_output=True,timeout=12)
                data=db.read_bytes()
                check=subprocess.run([sys.argv[1],'-readonly',db,'PRAGMA integrity_check;'],capture_output=True,timeout=12)
                assert (check.stdout,check.stderr,check.returncode,db.read_bytes())==(b'ok\n',b'',0,data)
                operations.append(dict(stdout=q.stdout,stderr=q.stderr,status=q.returncode,data=data))
                statements=[]
    return operations
passed=0;errors=[];images=0;reports=[]
for label,steps in histories():
    if 'rollback' in label or 'savepoint' in label:continue
    a,b=[trace(label,x,steps) for x in sys.argv[1:3]]
    images+=len(a)
    reports.append(dict(case=label,expected=summary(a),actual=summary(b)))
    if a==b:passed+=1
    else:
        errors.append((label,[[k for k in x if x[k]!=y[k]] for x,y in zip(a,b)]))
print('file restarts',passed,'of',passed+len(errors),'images',images,'differences',errors[:8])
Path(sys.argv[3]).write_text(json.dumps(dict(exact=passed,cases=passed+len(errors),images=images,failures=errors,traces=reports,cli=digest(Path(sys.argv[2]).read_bytes()),oracle=digest(Path(sys.argv[1]).read_bytes())),indent=2))

raise SystemExit(int(bool(errors) or passed!=60 or images!=96))
