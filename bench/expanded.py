#!/usr/bin/env python3
"""Verify the bundled captures and recompute each ratio from per-engine medians."""
from argparse import ArgumentParser
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

def main():
    parser = ArgumentParser()
    parser.add_argument("--enforce",action="store_true",help="require a speedup of at least two on each comparison")
    parser.add_argument("--json",type=Path)
    parser.add_argument("--legacy184",action="store_true",help="omit the six 100,000 row reopens added in 0.6.17")
    opt = parser.parse_args()
    base=Path(__file__).resolve().parent.parent
    def load(f):
        return json.loads((base/f).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temp:
        out=Path(temp)/"targets.json"
        subprocess.run([sys.executable,str(base/"bench"/"target.py"),str(base/"results"),str(base/"replication"),"--json",str(out)],check=True)
        core=json.loads(out.read_text())
    pairs={w["key"]:[a["sqlite"]/a["bloodlite"] for a in w["runs"]] for group in core.values() for w in group["rows"]}
    assert len(pairs)==114
    def add(key,left,right):
        assert len(left)==len(right)>0 and min(right)>0
        pairs.setdefault(key,[]).append(median(left)/median(right))
    for cpu in (6,7):
        scale=load(f"diagnostics/extra/scale{cpu}.json")
        assert not scale["failures"] and len(scale["workloads"])==28
        for w in scale["workloads"]:
            add("sizes/"+w["kind"]+str(w["size"]),w["sqlite"]["samples_us_per_row"],w["candidate"]["samples_us_per_row"])
        sessions=load(f"diagnostics/extra/sess{cpu}.json")["series"]
        assert len(sessions)==24
        for w in sessions:
            assert w["files"]["image.db"] and w["files"]["rows.bin"]
            add("sessions/"+w["query"]+str(w["n"]),[t[2] for t in w["values"][0]],[t[2] for t in w["values"][2]])
        mixed=load(f"diagnostics/mixed{cpu}.json")
        assert mixed["source"].startswith("3.55.0|") and len(mixed["workloads"])==18
        assert mixed["bloodlite_sha256"]==load("results/newcli.json")["bloodlite_sha256"]
        assert mixed["sqlite_sha256"]==load("results/newcli.json")["sqlite_sha256"]
        for w in mixed["workloads"]:
            assert w["exact"] and not w["issues"] and w["reference"]["exit"]==0 and w["reference"]["files"]["case.db"]
            add("mixed/"+w["id"],w["sqlite"]["samples_ms"],w["bloodlite"]["samples_ms"])
        if not opt.legacy184:
            large=load(f"diagnostics/large{cpu}.json")
            assert large["rows"]==100000 and len(large["workloads"])==6 and large["affinity"]==[cpu]
            assert large["sha256"][2]==mixed["bloodlite_sha256"] and large["sha256"][0]==mixed["sqlite_sha256"]
            fingerprints=(large["image"],large["oracle"],large["sha256"],[(r["sql"],r["stdout"]) for r in large["workloads"]])
            if cpu==6:
                original=fingerprints
            else:
                assert fingerprints==original
            for w in large["workloads"]:
                samples=w["samples_ms"]
                assert all(len(s)==24 for s in samples)
                assert [median(s) for s in samples]==w["median_ms"]
                add("large/"+w["query"],samples[0],samples[2])
    assert len(pairs)==(184 if opt.legacy184 else 190) and all(len(r)==2 for r in pairs.values())
    wins=sum(min(r)>1 for r in pairs.values())
    met=sum(min(r)>=2 for r in pairs.values())
    print(f"Expanded suite  {wins}/{len(pairs)} faster   {met}/{len(pairs)} at least twice as fast in both runs")
    for key,runs in pairs.items():
        if min(runs)<=1: print(key,*(f"{r:.5f}" for r in runs))
    if opt.json:
        opt.json.write_text(json.dumps(dict(wins=wins,met=met,count=len(pairs),pairs=pairs),indent=2)+"\n")
    return int(opt.enforce and met!=len(pairs))

if __name__=="__main__":
    raise SystemExit(main())
