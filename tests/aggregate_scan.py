#!/usr/bin/env python3
"""Check direct integer scans, fallback paths, result metadata and exact errors."""
from pathlib import Path
import subprocess,tempfile,itertools,sys,json,os
def main():
    os.environ.update(TZ='UTC',LC_ALL='C')
    exes=[Path(e).resolve() for e in sys.argv[1:3]]
    data=["", "(4,2,10),(1,3,NULL),(9,2,14),(6,NULL,-12)", "(1,1,'bad'),(2,'x',22),(4,0,9.5)",
          "(3,NULL,NULL),(2,NULL,NULL)", "(5,0,9223372036854775807),(7,0,1)", "(3,1,-9223372036854775808),(4,2,-1)"]
    queries=["sum(v)","SUM(v) AS gross, min(x), MAX(v), count(*), count(v)", "count(*) n","max(v)","min(v)","sum(DISTINCT v)",
             "sum(v) FILTER(WHERE x IS NOT NULL)", "sum(v+1)", "sum(q.v)", "count(DISTINCT x)", "total(v),avg(v)"]
    result=[]
    with tempfile.TemporaryDirectory() as tmp:
        dirs=[Path(tmp)/s for s in ("sqlite","bloodlite")]
        for d in dirs:d.mkdir()
        def pair(sql,flags):
            raw=[]
            for exe,d in zip(exes,dirs):
                p=subprocess.run([exe,*flags,'scan.db'],input=(sql+'\n').encode(),cwd=d,capture_output=True,timeout=10)
                raw.append([p.returncode,p.stdout,p.stderr,{f.name:f.read_bytes() for f in d.iterdir() if f.is_file()}])
            if raw[0]!=raw[1]:
                result.append([sql,flags,[[r[0],repr(r[1])[:100],repr(r[2])[:100]] for r in raw],raw[0][3]==raw[1][3]])
        total=0
        for vals in data:
            for d in dirs:
                if (d/"scan.db").exists():(d/'scan.db').unlink()
            sql='CREATE TABLE q(k INTEGER PRIMARY KEY,x INT,v);'
            if vals:sql+='INSERT INTO q VALUES'+vals+';'
            pair(sql,[]);total+=1
            for sel,where,flags in itertools.product(queries,['',' WHERE x=2',' WHERE x==0',' WHERE x=99',' WHERE k<7',' WHERE x IS NULL'],[['-header','-csv'],['-json']]):
                pair('SELECT '+sel+' FROM q'+where+';',flags);total+=1
    print(*(str(z)[:200] for z in result[:5]),sep='\n')
    print(f'{total-len(result)}/{total} exact aggregate sessions')
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(dict(total=total,failed=len(result),failures=result),indent=2)+'\n')
    return int(bool(result))
if __name__=='__main__':raise SystemExit(main())
