#!/usr/bin/env python3
"""Alternate the two executables. Timings are delimited inside the C client."""
from pathlib import Path
import tempfile,subprocess,sys,os,json,argparse,struct
from cli import stats,digest
work=[
    ('simple','Bound scalar',1,500),
    ('lookup','Primary key, 100 rows',100,300),
    ('lookup','Primary key, 1,000 rows',1000,200),
    ('lookup','Primary key, 10,000 rows',10000,64),
    ('sum','SUM, 10,000 rows',10000,32),
    ('filtered','Filtered SUM, 1,000 rows',1000,100),
    ('bulk','Batch INSERT, 500 rows',500,500),
    ('insert','Prepared INSERT, 100 rows',100,100),
    ('insert','Prepared INSERT, 500 rows',500,500),
]
def run_case(kind,label,n,ops):
    times={k:[] for k in programs}
    baseline=None
    differences=[]
    for i in range(args.reps+args.warmups):
        pair={}
        for name in list(programs)[::1 if i%2==0 else -1]:
            with tempfile.TemporaryDirectory(dir='.') as tmp:
                wd=Path(tmp)
                p=subprocess.run([programs[name],kind,str(n),str(ops)],cwd=wd,capture_output=True,timeout=60)
                if p.returncode!=0 or p.stderr: raise RuntimeError([name,kind,p.returncode,p.stderr[:200]])
                ms=int(p.stdout)/1e6
                if i>=args.warmups:times[name].append(ms)
                image=(wd/'image.db').read_bytes()
                rows=(wd/'rows.bin').read_bytes()
                pair[name]=(rows,image)
                if i==0:
                    test=subprocess.run([args.oracle.resolve(),'-readonly',wd/'image.db',
                        'PRAGMA integrity_check;SELECT k,bucket,points,label FROM t ORDER BY k;'],
                        capture_output=True,timeout=15)
                    if test.returncode or test.stderr or not test.stdout.startswith(b'ok\n') or (wd/'image.db').read_bytes()!=image:
                        raise AssertionError('integrity check failed')
                    if name=='sqlite':selected=test.stdout
                    elif selected!=test.stdout:raise AssertionError('logical rows differ')
        if baseline is None:baseline=pair
        if pair!=baseline:raise AssertionError('nondeterministic output')
        if pair['sqlite'][0]!=pair['bloodlite'][0]:raise AssertionError('result bytes differ')
        if i==0 and pair['sqlite'][1]!=pair['bloodlite'][1]:
            x,y=pair['sqlite'][1],pair['bloodlite'][1]
            differences=[j for j in range(max(len(x),len(y))) if x[j:j+1]!=y[j:j+1]]
            if args.keep:
                args.keep.mkdir(exist_ok=True)
                for name in programs:(args.keep/f'{kind}-{n}-{name}.db').write_bytes(pair[name][1])
    result=dict(id=f'{kind}{n}',label=label,seed_rows=n,units=ops,exact=not differences,differing_byte_count=len(differences),
        first_offsets=differences[:20],result_equal=True,readback_equal=True,integrity='ok')
    for who in times:
        result[who]=dict(**stats(times[who]),image_sha256=digest(baseline[who][1]),image_bytes=len(baseline[who][1]),
            rows_sha256=digest(baseline[who][0]),median_us_per_op=stats(times[who])['median_ms']*1000/ops,
            ops_per_second=1000*ops/stats(times[who])['median_ms'])
    ratio=result['bloodlite']['median_ms']/result['sqlite']['median_ms']
    result['timing_ratio']=ratio
    print(label,'us/op',*[round(result[k]['median_us_per_op'],4) for k in programs],round(ratio,2),'x',str(differences[:10]),flush=True)
    return result

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('oracle',type=Path);a.add_argument('sql_client',type=Path);a.add_argument('blood_client',type=Path)
    a.add_argument('out',type=Path);a.add_argument('--keep',type=Path)
    a.add_argument('--reps',type=int,default=15);a.add_argument('--warmups',type=int,default=3)
    args=a.parse_args()
    os.environ.update(TZ='UTC',LC_ALL='C')
    programs={'sqlite':args.sql_client.resolve(),'bloodlite':args.blood_client.resolve()}
    data=dict(repetitions=args.reps,warmups=args.warmups,affinity=sorted(os.sched_getaffinity(0)),load_before=os.getloadavg(),
              client_sha256={k:digest(v.read_bytes()) for k,v in programs.items()},source_sha256=digest(Path('client.c').read_bytes()))
    data['workloads']=[run_case(*spec) for spec in work]
    data['load_after']=os.getloadavg()
    args.out.write_text(json.dumps(data,indent=2)+'\n')
    sys.exit(0 if all(row['exact'] for row in data['workloads']) else 1)
