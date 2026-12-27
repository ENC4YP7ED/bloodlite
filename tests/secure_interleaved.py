"""Opt-in three-way regression check for two secure_delete sibling layouts.

Supply the pinned SQLite CLI followed by the baseline and candidate CLIs.
The diagnostic fails on a remaining candidate difference. Baseline results
stay visible even when the candidate fixes both histories.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import mixed_lifetime
import reopen_check


def record(program, steps):
    with tempfile.TemporaryDirectory() as work:
        return [reopen_check.inspect(str(program), Path(work), step) for step in steps]


def differences(ref, candidate):
    mismatches = []
    for i, (x, y) in enumerate(zip(ref, candidate, strict=True), 1):
        fields = [k for k in x if x[k] != y[k]]
        if not fields:
            continue
        issue = dict(step=i, fields=fields)
        if 'db' in fields:
            a, b = x['db'] or b'', y['db'] or b''
            first = next((j for j, (lhs, rhs) in enumerate(zip(a,b)) if lhs != rhs),
                         min(len(a),len(b)))
            page = first // 512
            issue.update(first_byte=first, page=page+1,
                         expected_header=a[page*512:page*512+12].hex(),
                         actual_header=b[page*512:page*512+12].hex())
        mismatches.append(issue)
    return mismatches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sqlite3', 'baseline', 'candidate'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    binaries = [p.resolve() for p in (args.sqlite3, args.baseline, args.candidate)]
    version = subprocess.check_output([binaries[0], '-version']).decode().strip()
    if not version.startswith('3.55.0 '):
        raise ValueError('Expected SQLite 3.55.0')
    reopen_check.REFERENCE = str(binaries[0])
    rows = []
    for name, steps in mixed_lifetime.histories():
        if name not in {'512-FAST-73-interleaved', '512-ON-73-interleaved'}:
            continue
        ref, prev, curr = [record(exe, steps) for exe in binaries]
        if any(s['exit'] or s['integrity'] != (0,b'ok\n',b'') for s in ref):
            raise RuntimeError('Unexpected reference failure')
        rows.append(dict(name=name, baseline=differences(ref,prev), candidate=differences(ref,curr),
                         expected=[reopen_check.record(s) for s in ref],
                         previous=[reopen_check.record(s) for s in prev],
                         actual=[reopen_check.record(s) for s in curr]))
    if len(rows) != 2:
        raise RuntimeError('Expected two interleaved histories')
    result = dict(version=version, sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in binaries],
                  histories=rows)
    if args.report:
        args.report.write_text(json.dumps(result, indent=2)+'\n')
    for row in rows:
        print(row['name'], 'baseline', row['baseline'][:1], 'candidate', row['candidate'][:1])
    return int(any(row['candidate'] for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
