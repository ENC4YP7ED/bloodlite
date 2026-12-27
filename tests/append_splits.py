#!/usr/bin/env python3
"""Compare every closed database around right-edge leaf splits and rollback."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

# First keys on successive leaves for the pinned reference schema.
EDGES = [178, 350, 522, 693, 864, 1035, 1207, 1378, 1549, 1721, 1892]


def item(k):
    return f"INSERT INTO t VALUES({k},{k%20},{k*37%1009},'item-{k:06}');"


def histories():
    create = "CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);"
    rows = [item(k) for k in range(1, EDGES[-1]+2)]
    steps = []
    pos = 0
    for j, k in enumerate(EDGES):
        # Include the last row that fits, then the split, then its first neighbour.
        pages = 2 if not j else j+3
        steps.extend([
            ((create if not pos else '')+'BEGIN;'+''.join(rows[pos:k-1])+'COMMIT;', pages),
            (rows[k-1], j+4), (rows[k], j+4)
        ])
        pos = k+1
    yield 'benchmark-reopen', 4096, steps
    yield 'benchmark-single-transaction', 4096, [
        (create+'BEGIN;'+''.join(rows)+'COMMIT;', len(EDGES)+3),
        ('SELECT count(*),max(k),sum(points) FROM t;', len(EDGES)+3)
    ]
    table = "CREATE TABLE t(k INTEGER PRIMARY KEY,v BLOB);"
    ins = lambda k,n: f'INSERT INTO t VALUES({k},zeroblob({n}));'
    for mode in ('OFF', 'FAST', 'ON'):
        for gap in (0,1):
            # Two local cells and their two pointer slots consume 512-gap bytes.
            prefix = f'PRAGMA secure_delete={mode};'
            yield f'gap-{gap}-{mode}', 512, [
                (prefix+table+ins(1,243)+ins(2,243-gap), 2),
                (prefix+'BEGIN;'+ins(3,243)+'ROLLBACK;', 2),
                (prefix+ins(3,243), 4),
                (prefix+ins(4,243), 4),
                (prefix+'SAVEPOINT s;'+ins(5,243)+'ROLLBACK TO s;RELEASE s;', 4),
                (prefix+ins(5,243), 5)
            ]
    for width in (512, 1024, 4096, 65536):
        keys = [-9223372036854775808,-1,0,127,128,16383,16384,72057594037927936,9223372036854775807]
        yield f'key-widths-{width}', width, [
            ((table if not j else '')+ins(key,width//2+1), 2 if not j else j+3)
            for j,key in enumerate(keys)
        ]
    yield 'interleaved', 512, [
        (table+'CREATE TABLE u(k INTEGER PRIMARY KEY,v BLOB);'+ins(1,280), 3),
        (ins(2,280), 5), (ins(1,300).replace('INTO t','INTO u'), 5),
        (ins(2,300).replace('INTO t','INTO u'), 7),
        (ins(3,280), 8), (ins(3,300).replace('INTO t','INTO u'), 9)
    ]


def run(exe,path,sql):
    proc = subprocess.run([exe,path],input=(sql+'\n').encode(),capture_output=True,timeout=60)
    return proc.returncode,proc.stdout,proc.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('engine')
    parser.add_argument('report',type=Path,nargs='?')
    args = parser.parse_args()
    failures = []
    total = traces = 0
    for name,width,steps in histories():
        traces += 1
        with tempfile.TemporaryDirectory() as d:
            a,b = [Path(d)/x for x in ('oracle.db','blood.db')]
            for j,(sql,pages) in enumerate(steps,1):
                total += 1
                if j==1:
                    sql=f'PRAGMA page_size={width};'+sql
                sql+='SELECT changes(),total_changes(),last_insert_rowid();PRAGMA page_count;'
                x,y = run(args.oracle,a,sql),run(args.engine,b,sql)
                expected = a.read_bytes()
                if x[0] or len(expected)!=pages*width:
                    raise RuntimeError((name,j,x,len(expected)//width,pages))
                actual = b.read_bytes() if b.exists() else b''
                error = dict(name=name,step=j)
                if x!=y:
                    error['cli'] = [repr(v)[:180] for v in (x,y)]
                if expected!=actual:
                    offset = next((p for p,(u,v) in enumerate(zip(expected,actual)) if u!=v),min(len(expected),len(actual)))
                    error['image'] = [len(expected), len(actual),offset]
                if run(args.oracle,b,'PRAGMA integrity_check;')!=(0,b'ok\n',b''):
                    error['integrity'] = False
                if len(error)>2:
                    failures.append(error)
                    print(error,flush=True)
    exact = total-len(failures)
    print(f'{exact}/{total} exact steps across {traces} histories')
    if args.report:
        args.report.write_text(json.dumps(dict(exact=exact,total=total,traces=traces,failures=failures),indent=2)+'\n')
    return int(bool(failures))


if __name__=='__main__':
    raise SystemExit(main())
