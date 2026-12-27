#!/usr/bin/env python3
"""Exercise rowid leaf fragments and separately report malformed-file diagnostics."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

import compare
from batch_shuffle import script


def image(seed, where, gap, reported):
    # Seed cells 1 and 2 occupy adjacent spans ending at the page end.
    result = bytearray(seed)
    top = int.from_bytes(seed[517:519], 'big')
    offset = int.from_bytes(seed[520:522], 'big')
    assert len(seed) == 1024 and seed[512] == 13 and seed[519] == 0
    assert int.from_bytes(seed[522:524], 'big') == top < offset
    result[517:519] = (top - gap).to_bytes(2, 'big')
    result[519] = reported
    if where in ('between', 'end'):
        stop = offset if where == 'between' else 512
        result[512+top-gap:512+stop-gap] = seed[512+top:512+stop]
        result[522:524] = (top - gap).to_bytes(2, 'big')
        if where == 'end':
            result[520:522] = (offset - gap).to_bytes(2, 'big')
    return bytes(result)


def probe(exe, raw):
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / compare.DB
        db.write_bytes(raw)
        proc = subprocess.run([exe, compare.DB, "PRAGMA integrity_check;"], cwd=folder,
                              capture_output=True, timeout=10)
        assert db.read_bytes() == raw
        return (proc.returncode, proc.stdout, proc.stderr)


def main():
    oracle, subject = [str(Path(p).resolve()) for p in sys.argv[1:]]
    if os.path.samefile(oracle, subject):
        raise SystemExit('Supply two different binaries')
    os.environ.update(TZ='UTC', LC_ALL='C', LANG='C')
    info = subprocess.check_output([oracle, '-version'], timeout=10)
    if not info.startswith(b'3.55.0 '):
        raise SystemExit('Expected SQLite 3.55.0')
    setup = "PRAGMA page_size=512; CREATE TABLE items(id INTEGER PRIMARY KEY, label TEXT, n INT);" + script([1, 2])
    with tempfile.TemporaryDirectory() as folder:
        a = compare.run(oracle, Path(folder), compare.Step(setup), 10)
    with tempfile.TemporaryDirectory() as folder:
        b = compare.run(subject, Path(folder), compare.Step(setup), 10)
    assert a == b and a['exit'] == 0
    results = []
    ok = (0, b'ok\n', b'')
    for where in ('start', 'between', 'end'):
        specs = [(n, n) for n in range(61)] + [(4, 3), (4, 5), (5, 0), (60, 59)]
        if where == 'start':
            specs.append((-1, 0))
        for gap, claimed in specs:
            data = image(a['db'], where, gap, claimed)
            left = probe(oracle, data)
            right = probe(subject, data)
            valid = gap == claimed
            assert (left == ok) == valid, (where, gap, claimed, left)
            if not valid:
                assert left[0] == 0 and b'*** in database main ***' in left[1]
            assert left == right, (where, gap, claimed, left, right)
            results.append(dict(where=where, gap=gap, claimed=claimed, valid=valid,
                                exact=left == right, reference=repr(left), subject=repr(right)))
    # Keep the boundary outside the ordinary writer limit as a separate check.
    boundary = image(a['db'], 'start', 61, 61)
    left = probe(oracle, boundary)
    right = probe(subject, boundary)
    assert left == right == ok, (left, right)
    report = dict(version=info.decode().strip(), cases=results,
                  boundary61=dict(exact=left == right, reference=repr(left), subject=repr(right)))
    print("Synthetic 61-byte leading gap matches")
    Path('fragment-limits.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    good = sum(r['valid'] for r in results)
    print(f"{good} exact valid pages and {len(results)-good} exact corruption diagnostics")


if __name__ == '__main__':
    main()
