#!/usr/bin/env python3
"""Check timing clients and baselines across both Linux run pairs."""
from pathlib import Path
import hashlib, json
kit = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
def require(ok, label):
    if not ok:
        raise ValueError(f"{label} timing binary mismatch")
d = kit / 'diagnostics'
sha = read(d / 'clients.json')
require(sha['current_cli'] == hashlib.sha256((kit / 'linux-x86_64/bloodlite').read_bytes()).hexdigest(), 'CLI')
required = [sha[k] for k in ('rt_ref', 'rt_previous', 'rt_current')]
for root in (kit, d / 'repeatability'):
    diag = root / 'diagnostics'
    for tag, cpu in (('results',6), ('replication',7)):
        series = root / tag
        require(read(series / 'roundtrip.json')['binaries'] == required, 'roundtrip')
        require(read(diag / f'extra/sess{cpu}.json')['binaries'] == required, 'extra sessions')
        for path, key in ((series/'scale.json','early_client'),(diag/f'extra/scale{cpu}.json','previous_client')):
            expected = dict(sqlite=sha['ref_client'],stable=sha[key],candidate=sha['current_client'])
            require(read(path)['sha256'] == expected, str(path.name))
        require(read(diag/f'large{cpu}.json')['sha256'] ==
            [sha['ref_cli'],sha['previous_cli'],sha['current_cli']], 'large')
        mixed = read(diag/f'mixed{cpu}.json')
        require((mixed['bloodlite_sha256'],mixed['sqlite_sha256']) == (sha['current_cli'],sha['ref_cli']), 'mixed')
        for row in mixed['workloads']:
            if row['id'].startswith('seeded-'):
                require(row['units'] == int(row['id'].split('-')[2])+1, row['id'])
for cpu in (6,7):
    versions = read(d / f'versions/mixed{cpu}.json')
    require([versions['previous_sha256'],versions['current_sha256']] ==
        [sha['previous_cli'],sha['current_cli']], 'mixed versions')
print('Client fingerprints match for all four Linux captures and both mixed-order comparisons.')
