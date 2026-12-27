#!/usr/bin/env python3
"""Build a standalone dashboard. All plotted ratios come from measured median times."""
from pathlib import Path
import json, csv, io, statistics, math, sys, hashlib, html
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
diag=root/'diagnostics'
read=lambda f:json.loads(f.read_bytes())
groups=read(root/'all-targets.json')
cases=[]
warm={}
for tag in ('6','7','6b','7b'):
    cpu=int(tag[0])
    f=read(diag/'aggregates'/f'agg{tag}.json')
    assert f['checked_processes']==1560 and f['verified_cli_images']==40 and f['cpu']==[cpu]
    assert len(f['workloads'])==40
    for workload in f['workloads']:
        for expr,val in workload['timings'].items():
            key=f"{workload['insertion']}/{workload['keys']}/{workload['rows']}/{expr}"
            def med(name):
                p=val[name]
                x=statistics.median(p['samples_ns'])
                assert len(p['samples_ns'])==12 and x==p['median_ns']
                return x
            warm.setdefault(key,[]).append([med('sqlite'),med('candidate'),med('baseline')])
assert len(warm)==360 and all(len(w)==4 for w in warm.values())
def rec(cat,key,unit,runs,expected=None,name=None):
    vals=[a/b for a,b,*_ in runs]
    if expected is not None:
        assert len(vals)==len(expected) and all(math.isclose(x,y,rel_tol=1e-10) for x,y in zip(vals,expected)),(cat,key,vals,expected)
    idx=vals.index(min(vals))
    cases.append(dict(group=cat,key=key,name=name or key,unit=unit,times=runs,ratios=vals,minimum=vals[idx],idx=idx))
sets={}
session_pairs={}
labels={}
def collect(key,unit,a,b,name=None):
    labels[key]=(unit,name or key)
    sets.setdefault(key,[]).append([a,b])
for run in (root,diag/'repeatability'):
    for series in read(run/'both.json').values():
        for row in series['rows']:
            for pair in row['runs']:
                collect(row['key'],pair['unit'],pair['sqlite'],pair['bloodlite'],pair['label'])
    for cpu in (6,7):
        d=run/'diagnostics'
        for v in read(d/'extra'/f'scale{cpu}.json')['workloads']:
            collect('sizes/'+v['kind']+str(v['size']),'µs/row',*[statistics.median(v[k]['samples_us_per_row']) for k in ('sqlite','candidate')])
        for v in read(d/'extra'/f'sess{cpu}.json')['series']:
            key=v['query']+str(v['n'])
            prev,now=[statistics.median(x[2] for x in v['values'][k]) for k in (1,2)]
            session_pairs.setdefault(key,[]).append(prev/now)
            collect('sessions/'+v['query']+str(v['n']),'ns',*[statistics.median(x[2] for x in v['values'][k]) for k in (0,2)])
        for v in read(d/f'mixed{cpu}.json')['workloads']:
            collect('mixed/'+v['id'],'ms',*[statistics.median(v[k]['samples_ms']) for k in ('sqlite','bloodlite')])
        for v in read(d/f'large{cpu}.json')['workloads']:
            collect('large/'+v['query'],'ms',v['median_ms'][0],v['median_ms'][2])
assert len(sets)==190
for row in groups['linux']['rows']:
    k=row['key']
    rec('linux',k,labels[k][0],sets[k],row['ratios'],labels[k][1])
w=diag/'windows'
control=read(w/'control.json')
paired=read(w/'insert67'/'paired.json')
assert paired['order']==['ABBA','BAAB']*4 and len(paired['captures'])==32
assert {'sqlite':paired['clients']['sqlite'],'bloodlite':paired['clients']['B']}==read(w/'embedded/embedded-a.json')['client_sha256']
def insert_times(rows,k,engine='bloodlite',n=100):
    samples=[]
    for r in rows:
        t=r['row']
        assert t['id']=='insert'+str(n) and t['exact'] and t['readback_equal'] and t['integrity']=='ok'
        vals=t[engine]['samples_ms']
        assert len(vals)==15
        if r['version']==k:
            samples.extend(ms*1000/n for ms in vals)
    return statistics.median(samples)
seq=paired['captures']
for i,order in enumerate(paired['order']):
    assert ''.join(c['version'] for c in seq[i*4:i*4+4])==order
previous_insert,current_insert=[insert_times(seq,k) for k in 'AB']
slower=sum(insert_times(seq[i:i+2],'B')>insert_times(seq[i:i+2],'A') for i in range(0,len(seq),2))
for i in ('0','1'):
    c=control['version'+i]
    assert c['sha256'][:2]==read(w/'startup.json')['sha256']
    assert all(len(s)==20 and statistics.median(s)==mid for s,mid in zip(c['samples'],c['median']))
for kind,src in (('portable','windows'),('text','win-text'),('embedded','embedded/embedded'),('startup',None)):
    fresh={}
    for i,tag in enumerate('ab'):
        data=read(w/(src+'-'+tag+'.json'))['workloads'] if src else read(w/'startup.json')['captures'][i]
        for x in data:
            if kind=='embedded':
                key=x['id']
                pair=[x[u]['median_us_per_op'] for u in ('sqlite','bloodlite')]
            elif src:
                key=x['query']
                pair=x['median_ms']
            else:
                key=str(x['count'])
                pair=x['median_ms']
            fresh.setdefault(key,[]).append(pair)
    cat='windows-'+kind
    for r in groups[cat]['rows']:
        key=r['key']
        rec(cat,key,'µs/op' if kind=='embedded' else 'ms',fresh[key],r['ratios'],'Launch + '+key+' × SELECT' if kind=='startup' else None)
for key,pairs in warm.items():
    rec('aggregates',key,'ns/op',pairs,{r['key']:r['ratios'] for r in groups['linux-aggregates']['rows']}[key])
assert len(cases)==573
history=diag/'thresholds-0632.json'
assert hashlib.sha256(history.read_bytes()).hexdigest()=='bff98b7839b589f3f0e19cad2c8e46bbe1f5f0afc8b6d9716a371bb72579a51a'
prior=read(history)
bykey={(r['group'],r['key']):r for r in prior['rows']}
assert len(bykey)==len(cases)
for row in cases:
    prev=bykey[(row['group'],row['key'])]
    assert len(prev['times'])==len(row['times']) and prev['unit']==row['unit']
    row['prior_minimum']=prev['minimum']
summary={}
for cat in dict.fromkeys(v['group'] for v in cases):
    rows=[r for r in cases if r['group']==cat]
    n=len(rows)
    wins=sum(r['minimum']>1 for r in rows)
    met=sum(r['minimum']>=2 for r in rows)
    low=min(rows,key=lambda a:a['minimum'])
    summary[cat]=dict(n=n,wins=wins,met=met,low=low['minimum'],key=low['key'])
    added=sum(r['prior_minimum']<2<=r['minimum'] for r in rows)
    lost=sum(r['minimum']<2<=r['prior_minimum'] for r in rows)
    prev=prior['summary'][cat]['met']
    assert met==prev+added-lost
    summary[cat].update(prior_met=prev,added=added,dropped=lost)
    if cat!='aggregates':
        assert (n,wins,met)==tuple(groups[cat][k] for k in ('count','wins','met'))
for q in sorted(f['queries']):
    z=[r for r in cases if r['group']=='aggregates' and r['key'].endswith('/'+q)]
    assert len(z)==40
    print(q,sum(r['minimum']>1 for r in z),sum(r['minimum']>=2 for r in z),round(min(r['minimum'] for r in z),3))
print(json.dumps(summary))
(root/'workloads.json').write_text(json.dumps(dict(summary=summary,rows=cases),ensure_ascii=False,indent=2)+'\n')
# Same previous Preview for all paired comparisons.
previous=read(root/'previous-0632.json')
before=[]
for group, label in [('bloodlite','Static CLI'),('dynamic','Dynamic CLI'),('mixed','Mixed sessions'),('scale','Insert sizes')]:
    entries=previous[group]['rows']
    assert len(entries)==previous[group]['count'] and all(len(q['ratios'])==2 for q in entries)
    before.append((label,[(x['key'],x['ratios']) for x in entries]))
assert len(session_pairs)==24 and all(len(r)==4 for r in session_pairs.values())
before.append(('Short sessions',list(session_pairs.items())))
before.append(('Warm aggregates',[(k,[old/b for a,b,old in series]) for k,series in warm.items()]))
lines=[]
for label,values in before:
    fast=sum(min(v)>1 for k,v in values)
    slow=sum(max(v)<1 for k,v in values)
    mixed=len(values)-fast-slow
    risk,ratios=min(values,key=lambda x:min(x[1]))
    lines.append(f'<tr><td>{label}<span>{len(values)} workloads</span></td><td>{fast}</td><td>{mixed}</td><td>{slow}</td><td>{min(ratios):.3f}×<span>{html.escape(risk)}</span></td></tr>')
    print(label,fast,mixed,slow,risk,round(min(ratios),4))
template=Path(__file__).with_name('report.html.in').read_text(encoding='utf-8')
output=template.replace('@@DATA@@',json.dumps(dict(summary=summary,rows=cases),ensure_ascii=False,separators=(',',':')).replace('</','<\\/'))
output=output.replace('@@PREVIOUS@@',''.join(lines))
# Publish the 14 new update and read tests separately so that the original
# 573 workload comparisons stay directly comparable across releases.
range_rows=[]
rangepath=diag/'range'/'timings'
ranges=read(rangepath/'summary.json')
assert len(ranges['captures'])==14
assert ranges['sha256']==dict(sqlite='f009ca67d6dcc79a47a63b0c13c68a5b0e6049b84be7f4305c4db5a7f3a1e234',preview='889abe3e803c1d62c4f64bb0248b0019e9b907ffec8b744bf2b1df4357c7689d',lab=hashlib.sha256((root/'linux-x86_64/bloodlite').read_bytes()).hexdigest())
inputs={}
for j,tag in enumerate(('6','7','6b','7b')):
    raw=read(rangepath/(tag+'.json'))
    assert raw['cpu']==[int(tag[0])] and raw['sha256']==ranges['sha256']
    assert set(raw['workloads'])==set(ranges['captures'])
    for k,r in raw['workloads'].items():
        evidence=(r['sql'],r['seed'],r['reference'])
        assert inputs.setdefault(k,evidence)==evidence
        assert r['reference']['status']==0 and r['reference']['stderr']==hashlib.sha256(b'').hexdigest()
        row=ranges['captures'][k][j]
        for engine in ('sqlite','preview','lab'):
            for field,suffix in (('times_ms',''),('cpu_ms','_cpu')):
                assert len(r[field][engine])==18 and statistics.median(r[field][engine])==row[engine+suffix]
        assert row['speedup']==row['sqlite']/row['lab'] and row['direct']==row['preview']/row['lab']
for k,series in ranges['captures'].items():
    assert len(series)==4
    if k=='update':label='First 100 of 1,000'
    elif k=='reopen':label='Read only'
    elif k=='rollback':label='Rollback'
    else:
        pos,n,num=k.split('-')
        label=f'{pos.capitalize()} {int(num):,} of {int(n):,}'
    v=min(series,key=lambda x:x['speedup'])
    direct=min(x['direct'] for x in series)
    range_rows.append(f'<tr><td>{label}</td><td>{v["sqlite"]:.3f}</td><td>{v["preview"]:.3f}</td><td>{v["lab"]:.3f}</td><td>{v["speedup"]:.3f}×</td><td>{direct:.3f}×</td></tr>')
assert len(range_rows)==14
output=output.replace('@@RANGE@@',''.join(range_rows))
text=(f'Across 32 extra captures of the Windows 100-row insert, the pooled median was {previous_insert:.4f} µs per row for 0.6.32 and {current_insert:.4f} µs for 0.6.33. The change in time per row was {(current_insert/previous_insert-1)*100:+.1f}%. The current build took longer in {slower} of 16 adjacent comparisons. The runs alternated the order of the two versions and used the same reference client. These diagnostic captures stay separate from the scores above.')
long_pair=read(w/'insert80'/'paired.json')
assert long_pair['order']==paired['order'] and len(long_pair['captures'])==32
for key in ['source_id','clients','driver','source','frequency_hz','A','B','warmups','repetitions']:
    assert long_pair[key]==paired[key],key
long_seq=long_pair['captures']
for i,order in enumerate(long_pair['order']):
    assert ''.join(c['version'] for c in long_seq[i*4:i*4+4])==order
long_a,long_b=[insert_times(long_seq,k,n=500) for k in 'AB']
long_slower=sum(insert_times(long_seq[i:i+2],'B',n=500)>insert_times(long_seq[i:i+2],'A',n=500) for i in range(0,len(long_seq),2))
text+=f' A separate 32 captures of the 500-row insert recorded {long_a:.4f} µs per row for 0.6.32 and {long_b:.4f} µs for 0.6.33 ({(long_b/long_a-1)*100:+.1f}%). The new build took longer in {long_slower} of 16 adjacent comparisons.'
output=output.replace('@@INSERT@@',text)
for idx,marker in enumerate(('@@SQL@@','@@BLOOD@@','@@CONTROL@@')):
    assert output.count(marker)==1
    output=output.replace(marker,' and '.join(format(control['version'+tag]['median'][idx],'.2f') for tag in '01'))
(root/'Benchmark.html').write_text(output,encoding='utf-8')
assert '@@' not in output
