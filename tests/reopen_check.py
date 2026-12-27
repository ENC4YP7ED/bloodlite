"""Replay both CLIs independently and retain raw digests at every restart."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile

import compare

def first_diff(left, right):
    if left is None or right is None:
        return None
    return next((k for k, (a, b) in enumerate(zip(left,right)) if a != b),
                min(len(left),len(right)))

def inspect(program, folder, step):
    result = compare.run(program,folder,step,10)
    db = folder / compare.DB
    if db.exists() and db.stat().st_size:
        # Never pass a database under test to the oracle in read/write mode.
        # WAL readers may create sidecars, so inspect a separate closed copy.
        with tempfile.TemporaryDirectory() as temp:
            shutil.copyfile(db,Path(temp)/compare.DB)
            check = subprocess.run([REFERENCE,'-readonly',compare.DB,'PRAGMA integrity_check;'],
                                   cwd=temp,capture_output=True,timeout=10)
        result['integrity'] = (check.returncode,check.stdout,check.stderr)
    else:
        result['integrity'] = None
    result['sidecars'] = {p.name:p.read_bytes() for p in folder.iterdir()
                          if p.is_file() and p != db}
    return result

def record(data):
    return {'exit':data['exit'],**{k:compare.digest(data[k]) for k in ('stdout','stderr','db')},
            'sidecars':{name:compare.digest(v) for name,v in data['sidecars'].items()},
            'integrity':repr(data['integrity'])}

def main(title, suite, filename):
    global REFERENCE
    if len(sys.argv)!=3:
        raise SystemExit('Supply the reference CLI and the BloodLite executable.')
    REFERENCE, subject = [str(Path(p).resolve()) for p in sys.argv[1:]]
    if os.path.samefile(REFERENCE,subject):
        raise SystemExit('Supply two different binaries.')
    os.environ.update(TZ='UTC', LC_ALL='C', LANG='C')
    info = subprocess.run([REFERENCE,'-version'],capture_output=True,check=True,timeout=10)
    if not info.stdout.startswith(b'3.55.0 '):
        raise SystemExit('Expected SQLite 3.55.0')
    report = dict(suite=title,version=info.stdout.decode().strip(),
                  reference=compare.digest(Path(REFERENCE).read_bytes()),
                  subject=compare.digest(Path(subject).read_bytes()),
                  cases=[],passed=0,steps=0,failed=0)
    for name, steps in suite:
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            case = dict(name=name,steps=[],passed=True)
            for i, step in enumerate(steps):
                report['steps']+=1
                a = inspect(REFERENCE,Path(left),step)
                b = inspect(subject,Path(right),step)
                fields=[k for k in a if a[k]!=b[k]]
                # A crash, timeout or failed integrity check cannot count as a match.
                if a['exit'] not in (0,1): fields.append('reference error')
                if a['integrity'] not in (None,(0,b'ok\n',b'')): fields.append('reference integrity')
                if fields:
                    case['passed']=False
                row=dict(sql_sha256=hashlib.sha256(step.sql.encode()).hexdigest(),
                         step=i+1,differences=fields,expected=record(a))
                if fields:
                    row.update(actual=record(b),sql=step.sql,first_difference={
                        k:first_diff(a[k],b[k]) for k in fields if k in ('stdout','stderr','db')})
                case['steps'].append(row)
            report['cases'].append(case)
            report['passed' if case['passed'] else 'failed']+=1
    Path(filename).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f"{report['passed']}/{len(report['cases'])} exact {title} cases ({report['steps']} steps)")
    return int(bool(report['failed']))
