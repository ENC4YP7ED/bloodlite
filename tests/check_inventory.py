#!/usr/bin/env python3
"""Check archived differential evidence. A passing run means no unexpected changes.
Use --enforce to reject the documented mismatches too. Use verify.sh for live comparisons.
"""
from pathlib import Path
import argparse, hashlib, json

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect(root):
    cli=sha(root/'linux-x86_64/bloodlite')
    abi=sha(root/'linux-x86_64/compat/libbloodlite_compat.a')
    def data(name):
        return json.loads((root/'diagnostics'/(name+'.json')).read_bytes())
    rows=[]
    def record(name,expected,total,observed):
        if not (0<=observed<=total and observed==expected):
            raise ValueError(f"{name} expected {expected} exact. Observed {observed}/{total}")
        rows.append(dict(name=name,exact=observed,total=total,open=total-observed))
    for name in ('inline-record','direct-scalar','aggregate-affinity','aggregate-reprepare','index-gaps','index-growth','index-shuffle','shuffle-growth','shuffle-boundary',
                 'retired-leaf-cases','retired-leaf-reuse','literal-pages','literal-one',
                 'schema-shapes','positional-insert','released-roots'):
        d=data(name)
        if d['candidate']!=abi or d['cases']<=0 or len(d['failures'])!=d['cases']-d['exact']:
            raise ValueError(name)
        record(name,d['cases'],d['cases'],d['exact'])
    for name in ('without-collations','index-files','foreign-read-open','readonly-dml','fold-pages','parameter-offsets'):
        d=data(name)
        n=len(d['cases'])
        if d['subject']['sha256']!=cli or n==0 or d['passed']+d['failed']!=n:
            raise ValueError(name)
        record(name,3 if name=='foreign-read-open' else n,n,d['passed'])
    for name in ('shell-print','scalar-order','scalar-planner','statement-random','shell-prompt','shell-input-edges','output-routes','output-controls','shell-controls','shell-checks','without-shuffle'):
        d=data(name)
        n=len(d['cases'])
        if not n: raise ValueError(name)
        record(name,n,n,d['passed'])
    for name, count, steps in (('schema-effects',36,180),('schema-rewrites',108,540),('schema-transitions',480,2380)):
        result=data(name)
        if result['subject']['sha256']!=cli or result['steps']!=steps or len(result['cases'])!=count:
            raise ValueError(name)
        record(name,count,len(result['cases']),sum(c['passed'] for c in result['cases']))
    prepared=data('prepared_pages')
    record('prepared-pages',70,len(prepared),sum(not errors for errors in prepared.values()))
    mixed=data('mixed-lifetime')
    if mixed['subject']['sha256']!=cli or mixed['steps']!=270:
        raise ValueError('mixed-lifetime')
    record('mixed-lifetime',90,len(mixed['cases']),sum(c['passed'] for c in mixed['cases']))
    sec=data('secure-interleaved')
    if sec['sha256'][2]!=cli or not all(c['baseline'] and c['baseline'][0]['first_byte']==1026 for c in sec['histories']):
        raise ValueError('secure-interleaved')
    record('secure-interleaved',2,len(sec['histories']),sum(not c['candidate'] for c in sec['histories']))
    name='partial-followup'
    d=data(name)
    if d['subject']['sha256']!=cli or d['steps']!=240 or len(d['cases'])!=120:
        raise ValueError(name)
    record(name,120,120,sum(c['passed'] for c in d['cases']))
    for name,total,steps,images,passed in (('session-setup',114,2112,450,114),('session-gaps',9,93,9,9),('compact-stage',200,4536,408,200),('staged-directory',144,2184,288,144),('reprepare-insert',150,2405,300,150),('append-extrema',114,15816,210,114)):
        d=data(name)
        if d['candidate']!=abi or (d['cases'],d['steps'],d['images'])!=(total,steps,images):
            raise ValueError(name)
        if d['exact']!=total-len(d['failures']) or any(c['fields']!=['stdout'] for c in d['failures']):
            raise ValueError(name)
        record(name,passed,total,d['exact'])
    name='statement-random-gaps'
    d=data(name)
    if d['sha256'][1]!=cli or len(d['cases'])!=31 or d['total']!=31:
        raise ValueError(name)
    record(name,31,31,sum(c['expected']==c['actual'] for c in d['cases']))
    for name,total,steps,passed in (('partial-transactions',312,936,312),('partial-key-rewrite',63,252,63),('partial-scan-order',32,64,32),('leaf-actions',128,384,128)):
        d=data(name)
        if d['subject']['sha256']!=cli or d['steps']!=steps or len(d['cases'])!=total:
            raise ValueError(name)
        record(name,passed,total,sum(c['passed'] for c in d['cases']))
    name='retired-restart-bloodlite'
    d=data(name)
    if d['cli']['sha256']!=cli or any(t['actual']!=t['expected'] for t in d['traces']):
        raise ValueError(name)
    record(name,60,len(d['traces']),d['exact'])
    for name, total, length in (('width-ordinary',96,8), ('width-ordinary-stress',192,8),
                                ('width-defaults',96,5), ('width-defaults-stress',192,5)):
        width=data(name)
        if (width['histories'],width['steps'])!=(total,total*length) or width['failures']:
            raise ValueError(name)
        record(name,total,total,total)
    for name, count, steps in (('operations',180,792),('directory-changes',243,1053),
                                ('delete-ranges',234,936),('delete-secure',234,936),('delete-multi',288,1152),
                                ('expire',191,573),('width-leaf',60,180)):
        d=data(name)
        if (d['subject']['sha256']!=cli or len(d['cases'])!=count or d['steps']!=steps
            or d['failed'] or d['passed']!=count):
            raise ValueError(name)
        if name=='expire':
            exact=sum(not t['errors'] for t in d['cases'])
        else:
            exact=sum(t['passed'] and all(not u['differences'] for u in t['steps']) for t in d['cases'])
        record(name,count,count,exact)
    d=data('round-boundaries')
    if len(d['cases'])!=308 or d['steps']!=748 or d['hashes'][2]!=cli: raise ValueError('round-boundaries')
    record('round-boundaries',308,308,sum(all(r['outcomes'][0]==r['outcomes'][2] for r in t['steps']) for t in d['cases']))
    d=data('point_prepare')
    if len(d)!=229: raise ValueError('point_prepare')
    record('point_prepare',229,len(d),sum(t['exact'] for t in d))
    d=data('packed-points')
    if len(d['cases'])!=1176 or d['cli']!=cli or d['probes']<1: raise ValueError('packed-points')
    record('packed-points',1176,len(d['cases']),sum(t['actual']==t['expected'] for t in d['cases']))
    d=data('aggregate_prepare')
    if len(d)!=161: raise ValueError('aggregate_prepare')
    record('aggregate_prepare',161,len(d),sum(t['exact'] for t in d))
    d=data('native-shell')
    if d['subject']!=cli or d['reference']!=data('round-boundaries')['hashes'][0] or d['steps']!=72 or d['os']!='posix':
        raise ValueError('native-shell')
    record('native-shell',58,len(d['cases']),sum(c['passed'] and all(s['expected']==s['actual'] for s in c['steps']) for c in d['cases']))
    d=data('packed-lease')
    record('packed-lease',30,len(d),sum(not t['mismatches'] for t in d))
    def fingerprint(r):
        return r['name'],[(s['sql_sha256'],s['expected']) for s in r['steps']]
    prior_hash=data('round-boundaries')['hashes'][1]
    for label,total,old_count,current_count in (('delete-multi',288,288,288),
                                                  ('competing',144,144,144),
                                                  ('competing-more',96,96,96),
                                                  ('ordered-branches',192,192,192),
                                                  ('ordered-branch-pages',144,144,144),
                                                  ('ordered-branch-single',28,28,28),
                                                  ('nested-branches',48,48,48),('overlap-order',144,144,144),('overlap-rowid',108,108,108)):
        a,b=data(label+'-prior'),data(label)
        if (b['subject']['sha256']!=cli or a['subject']['sha256']!=prior_hash
            or a['reference']!=b['reference'] or len(b['cases'])!=total
            or len(a['cases'])!=total or a['steps']!=b['steps'] or b['steps']!=total*(3 if label=='ordered-branch-single' else 4)):
            raise ValueError(label+' inputs')
        for old,new in zip(a['cases'],b['cases']):
            if fingerprint(old)!=fingerprint(new) or (old['passed'] and not new['passed']):
                raise ValueError(label+' reference or regression')
            if any(step['differences'] not in ([],['db']) for step in new['steps']):
                raise ValueError(label+' unexpected difference')
        if a['passed']!=old_count or b['passed']!=current_count: raise ValueError(label+' totals')
        if label!='delete-multi':
            record(label,current_count,total,sum(t['passed'] and all(not u['differences'] for u in t['steps']) for t in b['cases']))
    for label in ('file-scalars','file-volume'):
        d=data(label)
        if d['subject']!=cli or d['reference']!=data('round-boundaries')['hashes'][0] or d['platform']!='posix' or d['steps']!=83:
            raise ValueError(label)
        q=d['random_name_checks']
        if not (q['same_prefix'] and q['reference']==q['subject']==dict(valid=True,count=135,distinct=135)):
            raise ValueError('random name invariants')
        record(label,55,len(d['cases']),sum(c['passed'] and all(s['expected']==s['actual'] for s in c['steps']) for c in d['cases']))
    for label,total in (('live-integer',112),('idle-status',42)):
        d=data(label)
        if d['candidate']!=abi or d['cases']!=total or d['failures']:raise ValueError(label)
        record(label,total,d['cases'],d['exact'])
    d=data('schema-dependents')
    if d['subject']['sha256']!=cli or d['reference']!=data('competing')['reference'] or len(d['cases'])!=64 or d['steps']!=320:
        raise ValueError('schema dependencies')
    if [s['step'] for c in d['cases'] for s in c['steps'] if s['expected']['exit']!=0]!=[2]*20:
        raise ValueError('expected rejection histories')
    for label,total,old,prior_steps in (('schema-dependents',64,64,320),('trigger-scope',64,64,320),('schema-binding',120,120,600),('schema-aliases',30,30,150),('rename-scopes',123,123,615),('rename-guards',54,54,270)):
        a,b=data(label+'-prior'),data(label)
        if b['subject']['sha256']!=cli or a['subject']['sha256']!=prior_hash or a['reference']!=b['reference'] or b['reference']!=data('competing')['reference']:
            raise ValueError(label+' binaries')
        if a['steps']!=total*5 or b['steps']!=a['steps'] or len(a['cases'])!=total or len(b['cases'])!=total or a['passed']!=old:
            raise ValueError(label+' size')
        if sum(not s['differences'] for c in a['cases'] for s in c['steps'])!=prior_steps or b['passed']!=total:
            raise ValueError(label+' steps')
        for x,y in zip(a['cases'],b['cases']):
            if len(y['steps'])!=5 or fingerprint(x)!=fingerprint(y):
                raise ValueError(label+' different oracle or SQL')
        record(label,total,total,sum(c['passed'] and all(not s['differences'] for s in c['steps']) for c in b['cases']))
    for label,count,base,steps,passed in (
        ('deferred-update',121,121,363,121),('deferred-update-gaps',11,3,21,11),
        ('update-assignment-errors',40,16,96,40),('mutation-plans',204,53,461,204),
        ('primary-overwrites',192,72,336,192),('numeric-update',72,71,214,72),
        ('delete-window',120,53,226,104),('tuple-assignment',60,24,144,60),('catalog-rename-split',64,40,184,64)):
        a,b=data(label+'-prior'),data(label)
        if b['subject']['sha256']!=cli or a['subject']['sha256']!=prior_hash or a['reference']!=b['reference'] or b['reference']!=data('competing')['reference']:
            raise ValueError(label+' binaries')
        nstep=4 if label=='catalog-rename-split' else 3
        if a['steps']!=count*nstep or b['steps']!=a['steps'] or len(a['cases'])!=count or len(b['cases'])!=count or a['passed']!=base:
            raise ValueError(label+' sizes')
        if sum(not s['differences'] for c in a['cases'] for s in c['steps'])!=steps or b['passed']!=passed:
            raise ValueError(label+' steps')
        for x,y in zip(a['cases'],b['cases']):
            if len(y['steps'])!=nstep or fingerprint(x)!=fingerprint(y) or (x['passed'] and not y['passed']):
                raise ValueError(label+' changed oracle or regression')
        record(label,passed,count,sum(c['passed'] and all(not s['differences'] for s in c['steps']) for c in b['cases']))
    window=data('delete-window')
    wrong=[s for c in window['cases'] for s in c['steps'] if s['differences']]
    if len(wrong)!=32 or any(s['differences']!=['db'] for s in wrong):
        raise ValueError('delete-window gap changed')
    for label,count,steps,old in [('branch-gap',216,864,168),('update-reopen76',144,720,144),('update-failures',96,384,93)]:
        d=data(label)
        if d['sha256']!=dict(oracle=data('competing')['reference']['sha256'],preview=prior_hash,candidate=cli) or len(d['histories'])!=count:
            raise ValueError(label+' binary')
        if d['preview']['histories']!=old or d['candidate']!=dict(histories=count,steps=steps) or d['regressions']:
            raise ValueError(label+' evidence')
        items=[s for r in d['histories'] for s in r['steps']]
        if len(items)!=steps or any(s['candidate'] or s['digests']['oracle']!=s['digests']['candidate'] for s in items):
            raise ValueError(label+' raw output')
        record(label,count,count,d['candidate']['histories'])
    packed=data('packed-recovery')
    if len(packed)!=60:raise ValueError('packed recovery count')
    record('packed recovery',60,60,sum(not x['mismatches'] for x in packed))
    d=data('diskused')
    if d['subject']!=cli or d['reference']!='cff8823697f67068f11eb2ca988a875c3c3b839895f6ac35635df0f7a14f8072' or d['repeats']!=3 or d['portable'] or len(d['cases'])!=48:raise ValueError('diskused inputs')
    stable=[r for r in d['cases'] if not r['reference_unstable']]
    variable=[r for r in d['cases'] if r['reference_unstable']]
    if len(stable)!=36 or len(variable)!=12:raise ValueError('diskused nondeterminism')
    record('diskused stable',36,36,sum(r['exact'] and not r['differences'] and len(r['oracle'])==3 and r['oracle']==r['subject'] for r in stable))
    for r in variable:
        if not r['matched_except_identifier'] or r['exact'] or r['differences']!=['stderr'] or r['reference_unstable']!=['stderr'] or r['subject_unstable']!=['stderr']:
            raise ValueError('diskused variability')
        if len({x['stderr_shape_sha'] for x in r['subject']+r['oracle']})!=1:raise ValueError('diskused diagnostic')
        for x,y in zip(r['oracle'],r['subject']):
            if any(x[k]!=y[k] for k in ('code','files','stderr_len','stdout_sha')):raise ValueError('diskused metadata')
    for who in ('oracle','subject'):
        ids=[t for r in variable for p in r[who] for t in p['temporary_ids']]
        if len(set(ids))!=36 or len(ids)!=36:raise ValueError('diskused token count')

    # This file-service suite deliberately records missing features. Separate
    # filesystem metadata from raw status, stream and database comparisons.
    wf=data('writefile')
    steps=[s for c in wf['cases'] for s in c['steps']]
    if (wf['reference']!=d['reference'] or wf['subject']!=cli or wf['repeats']!=2 or len(wf['cases'])!=65 or len(steps)!=117
        or any(s['reference_unstable'] or s['subject_unstable'] for s in steps)):
        raise ValueError('writefile inputs')
    for s in steps:
        if s['sql_sha256']!=hashlib.sha256(s['sql'].encode()).hexdigest() or s['exact']!= (not s['differences']):
            raise ValueError('writefile step')
        if set(s['differences'])!={k for k in ('exit','stdout','stderr','db','files','metadata') if s['expected'][k]!=s['actual'][k]}:
            raise ValueError('writefile differences')
    # Re-run with a restrictive umask on both sides to isolate database
    # creation modes. Keep both versions and expose all permission differences.
    private=data('writefile-private')
    if wf['configuration']['umask']!='0o022' or private['configuration']['umask']!='0o077':
        raise ValueError('file mode profiles')
    if private['subject']!=cli or private['reference']!=wf['reference'] or private['repeats']!=2:raise ValueError('private profile binary')
    psteps=[s for c in private['cases'] for s in c['steps']]
    if len(private['cases'])!=65 or len(psteps)!=117:raise ValueError('private counts')
    for s,p in zip(steps,psteps):
        if (s['sql'],s['flags'],s['stdin'])!=(p['sql'],p['flags'],p['stdin']) or p['subject_unstable'] or p['reference_unstable']:
            raise ValueError('private replay inputs')
        diff={k for k in ('exit','stdout','stderr','db','files','metadata') if p['expected'][k]!=p['actual'][k]}
        if diff!=set(p['differences']) or p['exact']!= (not diff) or (diff and p['flags']!=['-safe']):raise ValueError('private mismatch')
        if set(s['differences'])!=diff|{'metadata'}:raise ValueError('default profile mismatch')
        meta=[dict(s[k]['metadata']) for k in ('expected','actual')]
        if [m.pop('probe.db')['mode'] for m in meta]!=['0o644','0o600'] or meta[0]!=meta[1]:raise ValueError('mode or timestamp')
    record('writefile 0077 steps',116,117,sum(s['exact'] for s in psteps))
    record('writefile 0077 histories',64,65,sum(c['passed'] and all(s['exact'] for s in c['steps']) for c in private['cases']))
    ex=data('export-history')
    if ex['subject']!=cli or ex['reference']!=wf['reference'] or len(ex['cases'])!=20 or len(ex['protections'])!=7:raise ValueError('export counts')
    record('export replay and close order',20,20,sum(not r['differences'] and r['subject']==r['oracle'] for r in ex['cases']))
    record('writefile byte steps',116,117,sum(not (set(s['differences'])-{'metadata'}) for s in steps))
    record('writefile 0022 histories',0,65,sum(c['passed'] and all(s['exact'] for s in c['steps']) for c in wf['cases']))
    for label,total,old,nsteps in (('aggregate-retained',216,216,34056),('retained-select',16,16,224),
                                   ('select-dependency',439,439,6730),('select-shadow',108,108,1920),('select-cursor',105,105,1646)):
        a,b=data(label+'-prior'),data(label)
        if a['candidate']!='d320dab2dd6b4988d5c47a6e2e9138f65e3981637c08324aee919817bc12d5a3' or b['candidate']!=abi:
            raise ValueError(label+' adapter')
        if any(a[k]!=b[k] for k in ('reference','client','oracle','cases','steps','images')) or a['exact']!=old:
            raise ValueError(label+' inputs')
        if b['cases']!=total or b['steps']!=nsteps or b['failures'] or b['images']!=total:raise ValueError(label+' results')
        record(label,total,total,b['exact'])
    tx=data('transactions-results')
    if tx['subject']['sha256']!=cli or not tx['cases']: raise ValueError('transaction histories')
    record('transaction histories',len(tx['cases']),len(tx['cases']),tx['passed'])
    f=data('functions')
    if f['extra'] or f['reported']+len(f['missing'])!=f['reference']:
        raise ValueError("function signatures")
    record('function signatures',188,f['reference'],f['reported'])
    return dict(version="0.6.33 Preview",reference="3.55.0",cli=cli,adapter=abi,comparisons=rows,
                missing_signatures=f['missing'],scope="Overlapping samples. No completeness or durability claim.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--enforce',action='store_true')
    p.add_argument('--json',type=Path)
    args=p.parse_args()
    d=inspect(Path(__file__).resolve().parents[1])
    for row in d['comparisons']:
        print(f"{row['name']:31} {row['exact']}/{row['total']}")
    if args.json: args.json.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
    raise SystemExit(int(args.enforce and any(r['open'] for r in d['comparisons'])))
