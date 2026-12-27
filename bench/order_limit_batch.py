#!/usr/bin/env python3
"""Measure a fixed batch of sorted reads per database open, including all I/O."""
import hashlib, itertools, json, random, statistics, subprocess, sys, tempfile, time
from pathlib import Path
def main():
    engines=[str(Path(f).resolve()) for f in sys.argv[1:4]]
    repeats=int(sys.argv[5]) if len(sys.argv)>5 else 12
    batch=int(sys.argv[6]) if len(sys.argv)>6 else 30
    orders=list(itertools.permutations(range(3)))
    rng=random.Random(911)
    rows=','.join(f"({k},{rng.randrange(971)},'label-{k%301:03d}')" for k in range(1,10001))
    schema="CREATE TABLE item(id INTEGER PRIMARY KEY,n INTEGER,label TEXT); INSERT INTO item VALUES "+rows+";"
    queries=['SELECT id,n FROM item ORDER BY n DESC,id LIMIT 20;',
             'SELECT id,label FROM item WHERE n>500 ORDER BY n,label DESC LIMIT 10 OFFSET 4;',
             'SELECT DISTINCT n FROM item ORDER BY n DESC LIMIT 20;']
    result=[]
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'test.db'
        a=subprocess.run([engines[0],db],input=schema.encode(),capture_output=True,check=True)
        assert not a.stdout and not a.stderr
        seed=db.read_bytes()
        for q in queries:
            sql=((q+'\n')*batch).encode()
            expected=None
            elapsed=[[] for _ in engines]
            for i in range(repeats+2):
                for engine in orders[i%len(orders)]:
                    then=time.perf_counter_ns()
                    p=subprocess.run([engines[engine],db],input=sql,capture_output=True,timeout=30)
                    ms=(time.perf_counter_ns()-then)/1e6
                    raw=(p.returncode,p.stdout,p.stderr)
                    if expected is None:
                        assert raw[0]==0 and raw[1] and not raw[2]
                        expected=raw
                    assert expected==raw and db.read_bytes()==seed and list(Path(tmp).iterdir())==[db],(q,engine,p.stderr)
                    if i>=2:elapsed[engine].append(ms)
            med=[statistics.median(v) for v in elapsed]
            print(q,'median ms',*(round(x,3) for x in med),flush=True)
            result.append(dict(query=q,batch=batch,engines=engines,samples=elapsed,medians=med,
                               order=orders,exact=True,database_sha256=hashlib.sha256(seed).hexdigest(),
                               engine_sha256=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in engines],
                               stdout_sha256=hashlib.sha256(expected[1]).hexdigest()))
    Path(sys.argv[4]).write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
