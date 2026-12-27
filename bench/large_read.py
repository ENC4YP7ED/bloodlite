"""Separate reopen test. No effect on the original 184 comparison score."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import cli


def run(reference, previous, current, dest):
    os.environ.update(TZ="UTC", LC_ALL="C")
    builds = [reference, previous, current]
    identity = subprocess.check_output([reference, ":memory:", "SELECT sqlite_source_id()"]).decode().strip()
    if not subprocess.check_output([reference, ":memory:", "SELECT sqlite_version()"]).startswith(b"3.55.0"):
        raise ValueError("Wrong SQLite test oracle")
    report = dict(affinity=sorted(os.sched_getaffinity(0)), oracle=identity, rows=100000,
                  labels=["SQLite", "previous", "candidate"], sha256=[cli.digest(p.read_bytes()) for p in builds],
                  warmups=3, repetitions=24, workloads=[])
    queries = {
        "point": "SELECT label,points FROM t WHERE k=50000;",
        "integer aggregates": "SELECT sum(points),min(k),max(k) FROM t;",
        "grouped": "SELECT bucket,count(*),sum(points) FROM t GROUP BY bucket ORDER BY bucket;",
        "top 20": "SELECT k,points FROM t ORDER BY points DESC,k LIMIT 20;",
        "projected text": "SELECT label,k,points FROM t ORDER BY points,k DESC LIMIT 50 OFFSET 17;",
        "filtered ties": "SELECT k,label FROM t WHERE points>=400 ORDER BY bucket DESC,points,k DESC LIMIT 128;",
    }
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        seed = cli.schema() + cli.values(report["rows"])
        subprocess.run([reference, "case.db"], cwd=work, input=seed.encode(), check=True)
        reference_bytes = (work / "case.db").read_bytes()
        report["image"] = cli.digest(reference_bytes)
        report["bytes"] = len(reference_bytes)
        orders = list(itertools.permutations(range(3)))
        for key, sql in queries.items():
            samples = [[], [], []]
            expected = None
            for i in range(-3, 24):
                for engine in orders[(i+3) % len(orders)]:
                    elapsed, actual, _ = cli.measure(builds[engine], work, sql, True)
                    if expected is None:
                        assert engine == 0
                        expected = actual
                    if actual != expected or actual[0] != 0 or actual[2]:
                        raise ValueError((key, engine, actual[0], cli.digest(actual[1]), actual[2][:100]))
                    if (work / "case.db").read_bytes() != reference_bytes or len(list(work.iterdir())) != 1:
                        raise ValueError((key, engine, "unexpected file change"))
                    if i >= 0:
                        samples[engine].append(elapsed)
            medians = [statistics.median(s) for s in samples]
            item = dict(query=key, sql=sql, stdout=cli.digest(expected[1]),
                        samples_ms=samples, median_ms=medians, ratio=medians[0] / medians[2],
                        previous_ratio=medians[1] / medians[2])
            print(key, [round(x,4) for x in medians], round(item["ratio"],3), round(item["previous_ratio"],3), flush=True)
            report["workloads"].append(item)
    dest.write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    run(*[Path(name).resolve() for name in sys.argv[1:]])
