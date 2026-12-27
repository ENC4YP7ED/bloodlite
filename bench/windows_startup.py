"""Separate Windows diagnostic for wall time of a minimal CLI invocation."""
from pathlib import Path
import windows_reopen as timing
import json
import os
import sys
import tempfile
from statistics import median


def main(oracle, product, dest):
    report=dict(labels=["SQLite", "BloodLite"], flags=["-newline",chr(30)],repetitions=20,warmups=4,
                sha256=[timing.digest(p.read_bytes()) for p in (oracle,product)], captures=[])
    with tempfile.TemporaryDirectory() as name:
        work=Path(name)
        os.environ.update(USERPROFILE=name,HOME=name,TZ="UTC",LC_ALL="C")
        for passno in range(2):
            results=[]
            for n in (1,100):
                sql="SELECT 1;"*n
                samples=[[],[]]
                for i in range(-4,20):
                    for k in ([0,1] if (i+passno)%2==0 else [1,0]):
                        ms,actual=timing.launch((oracle,product)[k],work,sql,":memory:",report["flags"])
                        assert actual==(0,b"1\x1e"*n,b""), (actual[0],repr(actual[1][:20]),repr(actual[2][:100]))
                        if i>=0:samples[k].append(ms)
                times=list(map(median,samples))
                results.append(dict(count=n,samples_ms=samples,median_ms=times,ratio=times[0]/times[1]))
                print(passno,n,times,round(times[0]/times[1],3))
            report["captures"].append(results)
    dest.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main(*(Path(n).resolve() for n in sys.argv[1:]))
