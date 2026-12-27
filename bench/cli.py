#!/usr/bin/env python3
"""Compare the released Linux BloodLite CLI to a standalone test oracle."""
import hashlib,json,os,platform,statistics,subprocess,sys,tempfile,time,resource
from pathlib import Path
from statistics import median
import argparse

def digest(data):
    return hashlib.sha256(data).hexdigest()

def files(path):
    return {f.name:dict(bytes=f.stat().st_size,sha256=digest(f.read_bytes())) for f in sorted(path.iterdir()) if f.is_file()}

def schema():
    return "CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);"

def values(n, start=1):
    return "INSERT INTO t VALUES "+",".join(f"({k},{k%20},{k*37%1009},'item-{k:06d}')" for k in range(start,n+start))+";"

def suite():
    yield ("startup","Startup + SELECT 1","SELECT 1;",0,False,1)
    yield ("hot","100 simple queries","SELECT 1;\n"*100,0,False,100)
    for n in (100,1000,10000):
        yield (f"bulk{n}",f"Insert {n:,} rows, one VALUES list","BEGIN;"+schema()+values(n)+"COMMIT; SELECT count(*),sum(points) FROM t;",0,True,n)
    for n in (100,1000):
        yield (f"single{n}",f"Insert {n:,} rows, separate statements","BEGIN;"+schema()+"\n"+"\n".join(values(1,i+1) for i in range(n))+"\nCOMMIT;SELECT count(*),sum(points) FROM t;",0,True,n)
    for n in (1000,10000):
        yield (f"get{n}",f"Reopen {n:,} rows and fetch one primary key",f"SELECT label,points FROM t WHERE k={n//2};",n,True,1)
        yield (f"sum{n}",f"Reopen and sum {n:,} rows","SELECT sum(points),min(k),max(k) FROM t;",n,True,1)
    yield ("repeated100","100 primary-key lookups after one reopen","\n".join(f"SELECT points FROM t WHERE k={i*97%10000+1};" for i in range(100)),10000,True,100)
    yield ("bulkRAM","In-memory VALUES, 1,000 rows","BEGIN;"+schema()+values(1000)+"COMMIT; SELECT count(*),sum(points) FROM t;",0,False,1000)
    yield ("singleRAM","In-memory individual statements, 1,000 rows","BEGIN;"+schema()+"\n"+"\n".join(values(1,i+1) for i in range(1000))+"\nCOMMIT;SELECT count(*),sum(points) FROM t;",0,False,1000)
    yield ("group","Group 10,000 rows into 20 buckets","SELECT bucket,count(*),sum(points) FROM t GROUP BY bucket ORDER BY bucket;",10000,True,1)
    yield ("sort","Top 20 of 10,000 rows","SELECT k,points FROM t ORDER BY points DESC,k LIMIT 20;",10000,True,1)
    yield ("update","Update 100 of 1,000 rows","BEGIN;UPDATE t SET points=points+1 WHERE k<=100;COMMIT;SELECT sum(points) FROM t;",1000,True,100)
    yield ("rollback","Roll back 100 deletes","BEGIN;DELETE FROM t WHERE k<=100;ROLLBACK;SELECT count(*) FROM t;",1000,True,100)
    yield ("join","Self join on 1,000 primary keys","SELECT count(*),sum(a.points+b.points) FROM t a JOIN t b ON b.k=a.k WHERE a.k>50;",1000,True,1)

def percentile(vals,p):
    x=sorted(vals)
    k=(len(x)-1)*p;i=int(k);j=min(i+1,len(x)-1)
    return x[i]+(x[j]-x[i])*(k-i)
def stats(times):
    return dict(median_ms=median(times),q1_ms=percentile(times,.25),q3_ms=percentile(times,.75),samples_ms=times)

def measure(exe,path,sql,disk):
    # Regular files outside the test directory avoid pipe blocking or shell transformations.
    with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        inp.write((sql+'\n').encode());inp.seek(0)
        args=[exe,'case.db' if disk else ':memory:']
        t0=time.perf_counter_ns()
        p=subprocess.Popen(args,stdin=inp,stdout=out,stderr=err,cwd=path)
        _,status,usage=os.wait4(p.pid,0)
        t1=time.perf_counter_ns()
        p.returncode=os.waitstatus_to_exitcode(status)
        out.seek(0);err.seek(0)
        return (t1-t0)/1e6,(p.returncode,out.read(),err.read()),usage.ru_utime+usage.ru_stime

def bench_cli(oracle,blood,reps,warmups,only):
    engines={'sqlite':oracle,'bloodlite':blood}
    seeds={}
    results=[]
    for tag,title,sql,count,disk,units in suite():
        if only and tag not in only:continue
        if count and count not in seeds:
            with tempfile.TemporaryDirectory(dir='.') as tmp:
                wd=Path(tmp)
                _,io,_=measure(oracle,wd,schema()+values(count),True)
                if io!=(0,b'',b''): raise RuntimeError(io)
                seeds[count]=(wd/'case.db').read_bytes()
        times={k:[] for k in engines};cpu={k:[] for k in engines}
        correct=True; expected=None; issues=[]
        for i in range(warmups+reps):
            pair={}
            for who in list(engines)[::1 if i%2==0 else -1]:
                with tempfile.TemporaryDirectory(dir='.') as tmp:
                    wd=Path(tmp)
                    if count:(wd/'case.db').write_bytes(seeds[count])
                    ms,io,process_seconds=measure(engines[who],wd,sql,disk)
                    raw={f.name:f.read_bytes() for f in sorted(wd.iterdir()) if f.is_file()}
                    if i>=warmups:
                        times[who].append(ms);cpu[who].append(process_seconds*1000)
                    pair[who]=(io,raw)
            if expected is None: expected=pair['sqlite']
            if pair['sqlite']!=expected: raise AssertionError('nondeterministic oracle '+tag)
            if expected[0][0]!=0 or expected[0][2]: raise RuntimeError((tag,expected[0]))
            if expected!=pair['bloodlite']:
                correct=False
                (ref,rf),(cand,cf)=expected,pair['bloodlite']
                diff=[n for n,a,b in zip(['exit','stdout','stderr'],ref,cand) if a!=b]
                for name in sorted(set(rf)|set(cf)):
                    a,b=rf.get(name,b''),cf.get(name,b'')
                    if name not in rf or name not in cf or a!=b:
                        diff.append(name+'@'+str(next((j for j,(aa,bb) in enumerate(zip(a,b)) if aa!=bb),min(len(a),len(b)))))
                issues.append(dict(pair=i,fields=diff,stderr=cand[2][:100].decode(errors='replace')))
        io,fs=expected
        record=dict(id=tag,label=title,units=units,seed_rows=count,seed_sha256=digest(seeds[count]) if count else None,
                    disk=disk,exact=correct,issues=issues,sql_sha256=digest((sql+'\n').encode()),
                    reference=dict(exit=io[0],stdout=digest(io[1]),stderr=digest(io[2]),files={k:digest(v) for k,v in fs.items()}))
        for who in engines:
            record[who]={**stats(times[who]),'cpu_median_ms':median(cpu[who])}
        ratio=record['bloodlite']['median_ms']/record['sqlite']['median_ms']
        record['ratio']=ratio if correct else None
        print(tag, 'ok' if correct else str(issues[0])[:100], *(round(record[w]['median_ms'],3) for w in engines),round(ratio,2),flush=True)
        results.append(record)
    return results

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('sqlite',type=Path);a.add_argument('bloodlite',type=Path)
    a.add_argument('out',type=Path);a.add_argument('--reps',type=int,default=11);a.add_argument('--warmups',type=int,default=2)
    a.add_argument('--only',nargs='*')
    args=a.parse_args()
    os.environ.update(TZ='UTC',LC_ALL='C')
    sql,bl=args.sqlite.resolve(),args.bloodlite.resolve()
    data=dict(sqlite_sha256=digest(sql.read_bytes()),bloodlite_sha256=digest(bl.read_bytes()),
              source_id=subprocess.check_output([sql,':memory:','SELECT sqlite_version(),sqlite_source_id()']).decode().strip(),
              version=subprocess.check_output([bl,'-version']).decode().strip(),platform=platform.platform(),
              cpu=next((x.split(':',1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),None),
              affinity=sorted(os.sched_getaffinity(0)),repetitions=args.reps,warmups=args.warmups,load_before=os.getloadavg())
    if not data['source_id'].startswith('3.55.0|'): raise ValueError('Wrong test oracle')
    data['workloads']=bench_cli(sql,bl,args.reps,args.warmups,args.only)
    data['load_after']=os.getloadavg()
    args.out.write_text(json.dumps(data,indent=2)+'\n')
    sys.exit(0 if all(row['exact'] for row in data['workloads']) else 1)
