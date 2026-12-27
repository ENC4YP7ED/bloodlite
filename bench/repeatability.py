#!/usr/bin/env python3
"""Compare the two independent pairs without selecting the faster pair."""
import json, math, sys, hashlib, subprocess, tempfile
from pathlib import Path

def read(f):
    return json.loads(f.read_text(encoding="utf-8"))

def recompute(path, outfile):
    subprocess.run([sys.executable,str(path/"bench"/"expanded.py"),"--json",str(outfile)],
                   check=True,stdout=subprocess.PIPE)
    payload=read(outfile)
    assert payload==read(path/"expanded.json")
    return payload

def main():
    root=Path(__file__).resolve().parent.parent
    second=root/"diagnostics"/"repeatability"
    with tempfile.TemporaryDirectory() as td:
        a,b=[recompute(path,Path(td)/("pass%d.json"%i)) for i,path in enumerate((root,second))]
    assert set(a["pairs"])==set(b["pairs"]) and len(a["pairs"])==190
    actual=hashlib.sha256((root/"linux-x86_64"/"bloodlite").read_bytes()).hexdigest()
    for path in (root,second):
        for run in ("results","replication"):
            r=read(path/run/"newcli.json")
            assert r["bloodlite_sha256"]==actual
            assert all(q["exact"] for q in r["workloads"])
            for name in ("newcli","newapi","paritycli","scale","cycles","newbatch","newcpu","roundtrip"):
                d=read(path/run/(name+".json"))
                reference=read(root/"results"/(name+".json"))
                rows=d if isinstance(d,list) else [d]
                expected=reference if isinstance(reference,list) else [reference]
                for entry,old in zip(rows,expected,strict=True):
                    for key in entry.keys():
                        if key.endswith("sha256"):
                            assert entry[key]==old[key], (name,key)
    ratios={k:a["pairs"][k]+b["pairs"][k] for k in a["pairs"]}
    assert all(len(values)==4 and all(math.isfinite(x) and x>0 for x in values) for values in ratios.values())
    def score(pairs):
        return dict(total=len(pairs),wins=sum(min(x)>1 for x in pairs.values()),
                    twice=sum(min(x)>=2 for x in pairs.values()))
    print(json.dumps({"primary":score(a["pairs"]),"repeat":score(b["pairs"]),
                      "all_four":score(ratios),"changed":sorted(k for k in ratios if (min(a["pairs"][k])>=2)!=(min(b["pairs"][k])>=2))},indent=2))
if __name__=="__main__":
    main()
