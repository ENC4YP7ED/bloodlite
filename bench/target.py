#!/usr/bin/env python3
"""Check throughput against SQLite in every recorded run, without rounding."""
from pathlib import Path
from statistics import median, quantiles
import argparse, json, math

def sample(label, unit, a, b, count, factor=1):
    if len(a)!=count or len(b)!=count or not all(math.isfinite(x) and x>0 for x in a+b):
        raise ValueError(f"{label} missing or invalid samples")
    sq,bl=median(a)*factor,median(b)*factor
    lo,_,hi=quantiles(a,method="inclusive")
    low,_,high=quantiles(b,method="inclusive")
    return dict(label=label,unit=unit,sqlite=sq,bloodlite=bl,ratio=sq/bl,
                target=sq/2,overlap=max(lo,low)<=min(hi,high),samples=count)

def measure(root):
    def read(name):
        return json.loads((root/(name+".json")).read_text())
    out={}
    for path,group in [('newapi','embedded'),('newcli','cli'),('paritycli','dynamic')]:
        for w in read(path)['workloads']:
            if not w['exact']: raise ValueError("unmatched result "+w['id'])
            api=group=='embedded'
            key=group+'/'+w['id']
            if key in out: raise ValueError("duplicate "+key)
            out[key]=sample(w['label'],'µs/op' if api else 'ms/launch',w['sqlite']['samples_ms'],
                            w['bloodlite']['samples_ms'],15,1000/w['units'] if api else 1)
    for w in read('newbatch'):
        if not w['exact'] or w['batch']!=20: raise ValueError("invalid sorted batch")
        out['order/'+w['query']]=sample(w['query'],'ms/20 reads',w['samples'][0],w['samples'][2],12)
    scale=read('scale')
    if scale['failures']:raise ValueError("insert byte mismatch")
    for w in scale['workloads']:
        out['scale/'+w['kind']+str(w['size'])]=sample(
            ('Prepared' if w['kind']=='insert' else 'Literal')+' · '+str(w['size']),'µs/row',
            w['sqlite']['samples_us_per_row'],w['candidate']['samples_us_per_row'],12)
    for w in read('cycles')['workloads']:
        if w['matched_images']!=840:raise ValueError("transaction images missing")
        s=w['samples_ns_per_transaction']
        out['cycles/'+w['name']]=sample(w['name'],'ns/txn',s['sqlite'],s['candidate'],6)
    for w in read('newcpu')['workloads']:
        for metric in ('cpu','wall'):
            out[metric+'/'+w['id']]=sample(w['label'],'µs/op',w['sqlite'][metric]['samples_ms'],
                                w['candidate'][metric]['samples_ms'],18,1000/w['units'])
    # Total time includes open, prepare, writes, reads, image copy and close.
    rt=read('roundtrip')
    if rt['columns']!=['writes','read','total'] or rt['units']!='ns':
        raise ValueError("unexpected round-trip columns")
    labels={'count':'Count rows','sum':'Sum integers','probe':'Key lookup','interleave':'Interleaved lookups'}
    for w in rt['series']:
        k='roundtrip/'+w['query']+str(w['n'])
        if k in out or w['n'] not in (16,351,500,8192) or set(w['files'])!={'image.db','rows.bin'}:
            raise ValueError("invalid round-trip sample")
        q,prev,new=w['values']
        for run in (q,prev,new):
            if len(run)!=12 or any(len(xs)!=3 or min(xs)<0 or xs[0]+xs[1]>xs[2] for xs in run):
                raise ValueError("inconsistent sample in "+k)
        out[k]=sample(labels[w['query']]+' · '+format(w['n'],',')+' rows','µs/total',
                      [v[2] for v in q],[v[2] for v in new],12,0.001)
        out[k]['previous']=median(v[2] for v in prev)*0.001
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path,nargs='+')
    parser.add_argument('--json',type=Path)
    parser.add_argument('--enforce',action='store_true',help='Return 1 if any comparison is below 2x in any run')
    args=parser.parse_args()
    if args.enforce and len(args.runs)<2:parser.error("--enforce needs at least two runs")
    runs=[measure(d) for d in args.runs]
    if any(set(d)!=set(runs[0]) for d in runs[1:]):raise ValueError("workloads differ")
    report={}
    all_met=True
    for group,n in [('embedded',9),('cli',19),('order',3),('scale',28),('cycles',2),('cpu',9),('wall',9),('dynamic',19),('roundtrip',16)]:
        keys=[key for key in runs[0] if key.startswith(group+'/')]
        if len(keys)!=n:raise ValueError("unexpected workload count "+group)
        rows=[]
        for key in keys:
            samples=[r[key] for r in runs]
            slowest=min(w['ratio'] for w in samples)
            rows.append(dict(key=key,runs=samples,minimum=slowest,meets=slowest>=2,
                            time_cut_needed=max(0,1-slowest/2)))
        win=sum(x['minimum']>1 for x in rows)
        met=sum(x['meets'] for x in rows)
        report[group]=dict(wins=win,met=met,count=n,rows=rows)
        all_met=all_met and met==n
        print(f'{group:9} {win:2}/{n} faster, {met:2}/{n} at least twice as fast in every run')
    if args.json:args.json.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    return int(args.enforce and not all_met)
if __name__=='__main__':raise SystemExit(main())
