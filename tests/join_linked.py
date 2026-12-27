"""Independent exact-order differential checks for the join planner.
Usage: python3 join_linked.py sqlite3 bloodlite [report.json]
"""
import json, random, subprocess, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

ref,sub=[Path(p).resolve() for p in sys.argv[1:3]]

def schema(style):
    ddl=[]
    for i in range(9):
        middle=f',active{i} INTEGER, description{i} TEXT' if style else f',counter{i} INTEGER'
        ddl.append(f'CREATE TABLE depot{i}(code{i} INTEGER, name{i} TEXT{middle})')
        if i<8:
            direction='DESC' if i%2 else 'ASC'
            suffix=f',name{i}' if i==7 else ''
            ddl.append(f'CREATE INDEX idx{i} ON depot{i}(code{i} {direction}{suffix})')
        extra=",NULL" if style else ""
        keys=[1,1] if i==8 else [2,1]
        rows=','.join(f"({k},'warehouse {i}-{2-j}',{j+1}{extra})" for j,k in enumerate(keys))
        ddl.append(f'INSERT INTO depot{i} VALUES {rows}')
    return ';'.join(ddl)+';'

def statements(seed,style):
    rng=random.Random(seed)
    for n in range(3,9):
        for trial in range(24):
            ids=rng.sample(range(7),n-1)
            linked=7 if trial%2 else 8
            ids.insert(rng.randrange(n),linked)
            parent=rng.choice([i for i in ids if i!=linked])
            attr='active' if style else 'counter'
            predicates=[]
            projection=[]
            for i in ids:
                if i==linked:
                    predicates.append(f'code{i}={attr}{parent}')
                    projection.append(f'name{i}')
                    continue
                size=rng.choice([1,2,2,3,4,5,6,7,8])
                values=','.join(map(str,range(size,0,-1)))
                predicates.append(f'code{i} IN ({values})' if size>1 else f'code{i}=1')
                projection.append(f'name{i}' if trial%4 or rng.getrandbits(1) else f'code{i}')
            mode='OFF' if trial%4>=2 else 'ON'
            names=','.join(f'depot{x}' for x in ids)
            yield (mode, f"PRAGMA automatic_index={mode}; SELECT {','.join(projection)} FROM {names} WHERE {' AND '.join(predicates)};")

def run(exe,path,sql,read):
    args=['-readonly','-quote','-header'] if read else []
    p=subprocess.run([exe,*args,path,sql],capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr

def check(entry):
    number,(mode,sql)=entry
    a=run(ref,left,sql,True)
    b=run(sub,right,sql,True)
    if a==b and a[0]==0:return None
    return dict(case=number,automatic=mode,sql=sql,exit=b[0],stderr=b[2][:250].decode('utf8','replace'))

bad=[]
total=0
with TemporaryDirectory() as work:
    for style in range(2):
        left=Path(work)/f'reference{style}.db'
        right=Path(work)/f'candidate{style}.db'
        for exe,path in [(ref,left),(sub,right)]:
            if run(exe,path,schema(style),False)!=(0,b'',b''): raise SystemExit('Fixture setup failed')
        sqls=list(statements(187839+style,style))
        with ThreadPoolExecutor(max_workers=4) as pool:
            bad.extend(row for row in pool.map(check,enumerate(sqls,total+1)) if row)
        total+=len(sqls)
report=dict(total=total,passed=total-len(bad),failed=len(bad),failed_without_automatic=sum(x['automatic']=='OFF' for x in bad),failures=bad)
Path(sys.argv[3] if len(sys.argv)>3 else 'join-linked.json').write_text(json.dumps(report,indent=2))
print(f"{report['passed']}/{total} exact, {report['failed_without_automatic']} differences with automatic_index OFF")
sys.exit(int(bool(bad)))
