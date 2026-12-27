#!/usr/bin/env python3
"""Compare warm in-memory transactions, excluding setup and image checks."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

if len(sys.argv) != 5:
    raise SystemExit("cycles.py sqlite-client baseline-client candidate-client report.json")
clients = dict(zip(("sqlite", "baseline", "candidate"), map(Path.resolve, map(Path, sys.argv[1:4]))))
orders = list(itertools.permutations(clients))
report = {"transactions_per_connection": 128, "connections_per_run": 40,
          "affinity": sorted(os.sched_getaffinity(0)), "workloads": [],
          "sha256": {k: hashlib.sha256(v.read_bytes()).hexdigest() for k,v in clients.items()}}
for write, description in enumerate(("empty", "bind_insert")):
    samples = {k: [] for k in clients}
    target = None
    checked = 0
    for i in range(-1, 6):
        for key in orders[max(i,0)]:
            with tempfile.TemporaryDirectory() as work:
                p = subprocess.run([clients[key], str(write)], capture_output=True, timeout=30, cwd=work)
                if p.stderr or p.returncode:
                    raise RuntimeError([key, description, p.returncode, p.stderr[:300]])
                for j in range(40):
                    image = (Path(work) / f"sample-{j:02}.db").read_bytes()
                    if target is None:
                        target = image
                    if not image or image != target:
                        raise AssertionError([description, key, i, j])
                    checked += 1
                if i >= 0:
                    samples[key].append(float(p.stdout))
    medians = {k: statistics.median(v) for k,v in samples.items()}
    report["workloads"].append(dict(name=description, matched_images=checked,
        image_sha256=hashlib.sha256(target).hexdigest(),
        median_ns_per_transaction=medians, samples_ns_per_transaction=samples))
    print(description, medians, "matched", checked)
Path(sys.argv[4]).write_text(json.dumps(report,indent=2)+"\n")
