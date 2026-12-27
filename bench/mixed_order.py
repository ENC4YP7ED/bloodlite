#!/usr/bin/env python3
"""Measure complete file-backed requests separately from the ordered insert sweep.
Only score a pair if the full file bytes, stdout, stderr and status all agree.
The two engines do not offer equivalent durability or concurrency guarantees.
"""
from pathlib import Path
import sys,os,subprocess,json
import cli

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tests'))
import batch_shuffle, random_shuffle

def workload():
    for tag, steps in batch_shuffle.histories():
        size=int(tag.split('-')[1])
        if size!=257 or not tag.endswith(('-scatter-commit','-oddeven-commit','-reverse-commit')):
            continue
        sql=' '.join(s.sql for s in steps[:3])
        yield tag,tag,sql,0,True,514 if 'oddeven' in tag else 257
    for tag,steps in random_shuffle.cases():
        width,size,draw=tag.split('-')
        if draw!='1' or size not in ('127','353'):
            continue
        sql=steps[0].sql+' SELECT count(*),sum(n) FROM items; PRAGMA integrity_check;'
        # Preserve the original case ID and seeded sequence. The negative
        # lower bound rounds down, so odd sizes here add a row.
        n = int(size)
        units = len(range(-n // 4, n - n // 4))
        yield 'seeded-'+tag,tag,sql,0,True,units

def main():
    ref,engine,out=map(Path,sys.argv[1:])
    os.environ.update(TZ='UTC',LC_ALL='C')
    source=subprocess.check_output([ref.resolve(),':memory:','SELECT sqlite_version(),sqlite_source_id()']).decode().strip()
    if not source.startswith('3.55.0|'): raise ValueError(source)
    cli.suite=workload
    samples=cli.bench_cli(ref.resolve(),engine.resolve(),20,4,None)
    assert len(samples)==18
    for record in samples:
        if record['reference']['exit']!=0: raise ValueError(record['id'])
        record['speedup']=1/record['ratio'] if record['exact'] else None
    data=dict(source=source,sqlite_sha256=cli.digest(ref.read_bytes()),bloodlite_sha256=cli.digest(engine.read_bytes()),
              affinity=sorted(os.sched_getaffinity(0)),workloads=samples,repetitions=20,warmups=4)
    out.write_text(json.dumps(data,indent=2)+'\n')
    return int(any(not row['exact'] for row in samples))

if __name__=='__main__':
    raise SystemExit(main())
