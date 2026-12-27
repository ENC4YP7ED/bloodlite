"""Rotate engines on read-only aggregate queries with a prebuilt SQLite file."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run(exes, target, n, reps):
    os.environ.update(TZ="UTC",LC_ALL="C",LANG="C")
    queries={
        "scalar":"SELECT sum(x),min(k),max(k) FROM t;",
        "count":"SELECT count(x),count(*),count(k),min(k),max(k) FROM t;",
        "grouped":"SELECT g,count(*),sum(x) FROM t GROUP BY g ORDER BY g;",
        "join":"SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON b.k=a.k WHERE a.k>50;",
        "filtered":"SELECT count(*),sum(x-x) FROM t WHERE k>132;",
        "sparse":"SELECT g,count(*),max(x),min(x),sum(x) FROM u GROUP BY g ORDER BY g;",
    }
    orders=list(itertools.permutations(range(3)))
    with tempfile.TemporaryDirectory() as work:
        db=Path(work)/"data.db"
        seed = (f"BEGIN;CREATE TABLE t(k INTEGER PRIMARY KEY,g INTEGER,x INTEGER,tag TEXT);"
                f"WITH RECURSIVE q(k) AS (SELECT 1 UNION ALL SELECT k+1 FROM q WHERE k<{n}) "
                "INSERT INTO t SELECT k,k%20,k*37%1009,printf('txt-%06d',k) FROM q;"
                "CREATE TABLE u(k INTEGER PRIMARY KEY,g INTEGER,x INTEGER);"
                "INSERT INTO u SELECT k, CASE WHEN k%23=0 THEN NULL ELSE (g-10)*101 END, x FROM t;"
                "COMMIT;PRAGMA integrity_check;")
        cmd=subprocess.run([exes[0],db.name],input=seed.encode(),capture_output=True,cwd=work,timeout=30)
        assert (cmd.returncode,cmd.stdout,cmd.stderr)==(0,b"ok\n",b"")
        base=digest(db)
        info=dict(engines=[digest(e) for e in exes],rows=n,order="reference, previous, current",image=base,
                  repetitions=reps,warmups=6,results={})
        for name,sql in queries.items():
            samples=[[],[],[]]
            expect=None
            for i in range(-6,reps):
                for engine in orders[i%6]:
                    args=[exes[engine],db.name]
                    payload=sql.encode()
                    before=time.perf_counter_ns()
                    r=subprocess.run(args,input=payload,capture_output=True,cwd=work,timeout=10)
                    dt=time.perf_counter_ns()-before
                    value=r.returncode,r.stdout,r.stderr
                    if expect is None:
                        assert engine==0 and not r.returncode and not r.stderr
                        expect=value
                    assert value==expect,(name,engine,i,str(value)[:100])
                    assert digest(db)==base and list(db.parent.iterdir())==[db]
                    if i>=0:
                        samples[engine].append(dt)
            med=[statistics.median(s)/1e6 for s in samples]
            info['results'][name]=dict(sql=sql,samples_ns=samples,median_ms=med,against_sqlite=med[0]/med[2],
                                      against_previous=med[1]/med[2],stdout=hashlib.sha256(expect[1]).hexdigest())
            print(name,[round(x,4) for x in med],round(med[0]/med[2],3),round(med[1]/med[2],3),flush=True)
        Path(target).write_text(json.dumps(info,indent=2)+"\n")

if __name__=="__main__":
    run([Path(s).resolve() for s in sys.argv[1:4]],sys.argv[4],int(sys.argv[5]),int(sys.argv[6]))
