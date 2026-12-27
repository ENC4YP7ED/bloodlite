"""Verify the speed target on *all* measured runs. No workload weighting."""
import argparse, hashlib
import json
import math
from pathlib import Path
from statistics import median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def windows(a, b, mode):
    require(a["sha256"] == b["sha256"] and a["image"] == b["image"], mode)
    require(a["labels"] == b["labels"] == ["SQLite", "BloodLite"], mode)
    require(a["flags"] == b["flags"] == ([] if mode == "text" else ["-newline", "\x1e"]), mode)
    require(len(a["workloads"]) == len(b["workloads"]) == 6, mode)
    for x, y in zip(a["workloads"], b["workloads"]):
        require(x["query"] == y["query"] and x["stdout"] == y["stdout"], mode)
        require(all(r["exact"] and r["defaults_equal"] == (mode == "text") for r in (x,y)), mode)
        yield x["query"], [raw_ratio(r) for r in (x,y)]


def raw_ratio(row):
    require(len(row["samples_ms"]) == 2, "engine count")
    for samples, recorded in zip(row["samples_ms"], row["median_ms"]):
        require(len(samples) == 20 and median(samples) == recorded, "CLI samples")
    a,b = row["median_ms"]
    require(math.isclose(a/b, row["ratio"], rel_tol=1e-12), "CLI ratio")
    return a/b


def embedded(a, b):
    require(a["client_sha256"] == b["client_sha256"], "embedded clients")
    require(len(a["workloads"]) == len(b["workloads"]) == 9, "embedded size")
    for x, y in zip(a["workloads"], b["workloads"]):
        require(x["id"] == y["id"] and x["units"] == y["units"], "embedded workload")
        ratios = []
        for r in (x,y):
            require(r["exact"] and r["result_equal"] and r["readback_equal"], r["id"])
            left, right = r["sqlite"],r["bloodlite"]
            for field in ("rows_sha256","image_sha256"):
                require(left[field] == right[field] == x["sqlite"][field], field)
            for record in (left,right):
                samples = record["samples_ms"]
                require(len(samples) == 15 and median(samples)==record["median_ms"], r["id"])
                require(r["units"] > 0 and all(math.isfinite(v) and v > 0 for v in samples), r["id"])
                require(math.isclose(median(samples)*1000/r["units"], record["median_us_per_op"],
                                     rel_tol=1e-12), r["id"])
            value = median(left["samples_ms"])/median(right["samples_ms"])
            require(math.isclose(value,r["speedup"],rel_tol=1e-12), r["id"])
            ratios.append(value)
        yield x["id"], ratios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", type=Path)
    parser.add_argument("--enforce", action="store_true", help="fail if any timed comparison misses 2x")
    args = parser.parse_args()
    base = args.kit.resolve()
    d = base/"diagnostics"
    w = d/"windows"
    linux = [load(p/"expanded.json")["pairs"] for p in (base,d/"repeatability")]
    require(len(linux[0])==190 and linux[0].keys()==linux[1].keys(), "Linux coverage")
    groups = {"linux": {k:linux[0][k]+linux[1][k] for k in linux[0]}}
    for folder,profile in (("windows","portable"),("win-text","text")):
        a,b = [load(w/f"{folder}-{i}.json") for i in "ab"]
        groups["windows-"+profile] = dict(windows(a,b,profile))
    start = load(w/"startup.json")
    require(start["sha256"] == load(w/"windows-a.json")["sha256"], "startup binary")
    require(start["labels"] == ["SQLite","BloodLite"] and start["flags"]==["-newline","\x1e"], "startup")
    require(len(start["captures"]) == 2 and all(len(c)==2 for c in start["captures"]), "startup count")
    groups["windows-startup"] = {}
    for x,y in zip(*start["captures"]):
        require(x["count"]==y["count"], "startup type")
        groups["windows-startup"][str(x["count"])] = [raw_ratio(x),raw_ratio(y)]
    groups["windows-embedded"] = dict(embedded(*[load(w/"embedded"/f"embedded-{i}.json") for i in "ab"]))
    groups["linux-aggregates"] = {}
    seen = {}
    for tag in ('6','7','6b','7b'):
        cpu=int(tag[0])
        a = load(d/'aggregates'/f'agg{tag}.json')
        require(a['libraries']['candidate']['engine']==hashlib.sha256((base/'linux-x86_64/compat/libbloodlite_compat.a').read_bytes()).hexdigest(), 'aggregate ABI')
        require(a['cpu']==[cpu] and a['reps']==12 and a['checked_processes']==1560 and a['verified_cli_images']==40, 'aggregate checks')
        for w in a['workloads']:
            for expr, vals in w['timings'].items():
                key = f"{w['insertion']}/{w['keys']}/{w['rows']}/{expr}"
                proof = (w['image'], w['results'], w['loops'])
                require(seen.setdefault(key, proof)==proof, 'aggregate results across runs')
                for k in ('sqlite','baseline','candidate'):
                    v = vals[k]
                    require(len(v['samples_ns'])==12 and median(v['samples_ns'])==v['median_ns'] and min(v['samples_ns'])>0, 'aggregate samples')
                groups["linux-aggregates"].setdefault(key,[]).append(vals['sqlite']['median_ns']/vals['candidate']['median_ns'])
    report = {}
    for label, rows in groups.items():
        details = []
        for key,ratios in rows.items():
            require(len(ratios)==(4 if label in ("linux","linux-aggregates") else 2), key)
            require(all(math.isfinite(r) and r>0 for r in ratios),key)
            v = min(ratios)
            details.append(dict(key=key, ratios=ratios, minimum=v, faster=v>1, twice=v>=2,
                                required_time_reduction=max(0.0,1.0-v/2)))
        details.sort(key=lambda t:t["minimum"])
        n = len(details)
        wins = sum(r["faster"] for r in details)
        met = sum(r["twice"] for r in details)
        print(f"{label}  {wins}/{n} faster  {met}/{n} at 2x  minimum {details[0]['minimum']:.4f}x")
        report[label] = dict(count=n,wins=wins,met=met,rows=details)
    require([g["count"] for g in report.values()] == [190,6,6,2,9,360],"missing workloads")
    if args.json:
        args.json.write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8")
    return int(args.enforce and any(g["met"]!=g["count"] for g in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
