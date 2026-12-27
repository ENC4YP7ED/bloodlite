#!/usr/bin/env python3
"""Check prepared/batch insert equivalence and scaling near serial type and page transitions."""
from itertools import permutations
import sys,subprocess,tempfile,pathlib,os,json,statistics,hashlib
from cli import stats
names = ['sqlite','stable','candidate']
programs = [pathlib.Path(p).resolve() for p in sys.argv[1:4]]
def sha(data):
    return hashlib.sha256(data).hexdigest()
dest = pathlib.Path(sys.argv[4])
report = dict(sha256={k:sha(p.read_bytes()) for k,p in zip(names,programs)},workloads=[],failures=[],affinity=sorted(os.sched_getaffinity(0)))
orders = list(permutations(range(3)))
for count in (1, 2, 16, 127, 128, 177, 178, 179, 349, 350, 351, 512, 2048, 8192):
    target = None
    for how in ('bulk','insert'):
        timings = {name:[] for name in names}
        # One excluded warmup per engine, then all six orderings twice.
        for rep in range(-1,12):
            for engine in orders[rep%6]:
                key = names[engine]
                with tempfile.TemporaryDirectory(dir='.') as tmp:
                    p = subprocess.run([programs[engine], how,str(count),str(count)],cwd=tmp,capture_output=True,timeout=60)
                    if p.returncode or p.stderr:
                        raise RuntimeError([key,how,count,p.returncode,p.stderr[:200]])
                    files = {f.name:f.read_bytes() for f in pathlib.Path(tmp).iterdir() if f.is_file()}
                    if set(files) != {'image.db','rows.bin'} or int.from_bytes(files['rows.bin'],'little')!=count:
                        raise RuntimeError('missing or unexpected result')
                    if target is None:
                        target = files
                    if files != target:
                        report['failures'].append([key,count,how,rep,{k:sha(v) for k,v in files.items()}])
                    if rep>=0:timings[key].append(int(p.stdout)/count/1000)
        row = dict(size=count,kind=how,hashes={k:sha(v) for k,v in target.items()})
        for key in names:
            t=stats(timings[key])
            row[key]={k.replace('_ms','_us_per_row'):v for k,v in t.items()}
        report['workloads'].append(row)
        print(how,count,*[round(statistics.median(timings[k]),4) for k in names],flush=True)
dest.write_text(json.dumps(report,indent=2)+'\n')
if report['failures']:raise SystemExit(1)
