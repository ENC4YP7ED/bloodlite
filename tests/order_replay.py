"""Record closed-file index-order histories for portable CLI and Wasm replay."""
from pathlib import Path
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zlib

import compare
import competing
import competing_more
import ordered_branches
import ordered_branch_pages
import ordered_branch_single

GROUPS = (competing, competing_more, ordered_branches, ordered_branch_pages, ordered_branch_single)
TOTALS = (604, 2388)
PIN = '3.55.0 2026-12-07 14:18:39 c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985'


def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def main():
    if len(sys.argv) != 3:
        raise SystemExit('Supply the pinned SQLite CLI and the fixture destination directory.')
    oracle = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2])
    os.environ.update(TZ='UTC', LC_ALL='C', LANG='C')
    version = subprocess.run([oracle, '-version'], capture_output=True, check=True, timeout=10)
    if not version.stdout.decode().startswith(PIN):
        raise SystemExit('Expected the pinned SQLite 3.55.0 source ID.')
    cases, replay = [], []
    names = set()
    for module in GROUPS:
        for name, steps in module.histories():
            label = module.__name__ + '/' + name
            if label in names:
                raise ValueError(f'Duplicate history {label}')
            names.add(label)
            group, packed = [], []
            with tempfile.TemporaryDirectory() as work:
                folder = Path(work)
                for step in steps:
                    if step.database != compare.DB:
                        raise ValueError(f'{label} requires a closed-file replay')
                    ref = compare.run(oracle, folder, step, 10)
                    if ref['exit'] != step.expected_exit or ref['db'] is None:
                        raise RuntimeError(f'{label} reference failed at step {len(group)+1}')
                    if any(p.name != compare.DB for p in folder.iterdir()):
                        raise RuntimeError(f'{label} has an unexpected sidecar')
                    db = sha(ref['db'])
                    row = dict(sql=step.sql, database=step.database, flags=step.flags, stdin=step.stdin,
                               stdout=sha(ref['stdout']), stderr=sha(ref['stderr']), code=ref['exit'], db=db)
                    group.append(row)
                    packed.append([step.sql, row['stdout'], row['stderr'], row['code'], db, db, step.flags, step.stdin])
            cases.append(dict(name=label, steps=group))
            replay.append([label, packed])
    totals = (len(replay), sum(len(q[1]) for q in replay))
    if totals != TOTALS:
        raise ValueError(f'Unexpected replay count {totals}')
    src = Path(__file__).with_name('preview-shuffle.cjs').read_text(encoding='utf-8')
    if 'preview-shuffle.b64' not in src or '2367' not in src or '7765' not in src:
        raise ValueError('Replay driver template has changed')
    src = src.replace('preview-shuffle.b64', 'preview-order.b64').replace('2367', str(totals[0])).replace('7765', str(totals[1]))
    out.mkdir(parents=True, exist_ok=True)
    (out / 'order-wasm.json').write_bytes(json.dumps(cases, separators=(',', ':')).encode())
    data = json.dumps(replay, separators=(',', ':')).encode()
    (out / 'preview-order.b64').write_bytes(base64.b64encode(zlib.compress(data, 9)))
    (out / 'preview-order.cjs').write_bytes(src.encode())
    print(*totals, sha(oracle.read_bytes()))


if __name__ == '__main__':
    main()
