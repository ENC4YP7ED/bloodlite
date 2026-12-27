"""Differential native shell tests. Each history has the same cwd for both engines."""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile, time
def sha(data):
    return hashlib.sha256(data).hexdigest()
def cases():
    for k,s in enumerate(["NULL","''","'.'","'..'","'/'","'/a/../b'","'missing'","'only/../x'",
         "'dir/file'","'dir/./file'","'dir/..'","'dir//file///'","'dir/missing/..'","'.././dir'",
         "'ä-雪🩸/x'","'dir/'||'file'","'a'||char(0)||'b'","42","12.5","x'646972'","x'610062'"]):
        yield 'path-'+str(k),[f"SELECT typeof(realpath({s})),hex(realpath({s}));"]
    values=["NULL","0","1","1.75","-1","-1.75","'2e1'","'4xyz'","x'3132'","4294967297","0.1","'13.22'"]
    for k,s in enumerate(values):
        yield 'delay-'+str(k),[f"SELECT typeof(usleep({s})),usleep({s});"]
    if os.name!='nt':
        for k,s in enumerate(["'alias'","'alias/file'","'link'","'broken'","'loop'","x'FF002F'","'alias/../x'"]):
            yield 'link-'+str(k),[f"SELECT hex(realpath({s}));"]
    else:
        for k,s in enumerate(["C:/x/../y","C:/","\\absent","C:\\A\\B","C:","c:\\Test","A/../B//C/"]):
            yield 'dos-'+str(k),[f"SELECT hex(realpath('{s}'));"]
    for f in ['usleep','realpath']:
        for k,expr in enumerate(['','1,2']):
            yield f+'-arity-'+str(k),[f"select {f}({expr});"]
        yield f+'-unsafe',[f"create view v as select {f}(0) as n;","pragma trusted_schema=off;select n from v;","select n from v;"]
        yield f+'-generated',[f"create table g(i,j generated always as ({f}(i)));"]
        yield f+'-index',["create table a(i);",f"create index x on a({f}(i));"]
    yield "catalog",["SELECT name,builtin,type,enc,narg,flags FROM pragma_function_list WHERE name IN ('usleep','realpath');SELECT capable('realpath'), capable('usleep');"]
    yield "delay-measured",["select usleep(70000);"]
    yield "short-circuit",["select case when 0 then usleep(120000) else 42 end,coalesce('ok',realpath('xx'));"]
    yield "lookup",["create table t(a);insert into t values('dir'),(''),(null),('missing'),('dir/file');",
                    "select rowid,realpath(a),usleep(0) from t order by rowid;",
                    "begin; update t set a=realpath(a);rollback;select * from t;",
                    "update t set a=realpath(a);select * from t;","pragma integrity_check;select * from t;"]
    yield "stored",["create table t(a,b);create view v as select realpath(a) as p,usleep(b) as u from t;",
                    "insert into t values('dir',1),('missing',0);","select * from v;"]
    yield "trigger",["create table t(a);create table log(b);create trigger tr after insert on t begin insert into log values(realpath(new.a));end;",
                     "insert into t values('dir/file');select * from log;","select * from log;"]
    yield "nested",["select realpath(realpath('dir/file')),realpath('dir/../x'),usleep(2);"]
    yield "rename",["select ReAlPaTh('.'),\"usleep\"('0'),realpath('a..b');"]
def run(exe,cwd,steps,opts):
    db=cwd/'native.db'
    results=[]
    for sql in steps:
        start=time.perf_counter_ns()
        p=subprocess.run([exe,*opts,db.name,sql],capture_output=True,timeout=8,cwd=cwd)
        elapsed=time.perf_counter_ns()-start
        files={f.name:sha(f.read_bytes()) for f in sorted(cwd.glob('native.db*')) if f.is_file()}
        results.append((dict(stdout=sha(p.stdout),stderr=sha(p.stderr),exit=p.returncode,files=files),elapsed,p.stdout,p.stderr))
    for f in cwd.glob('native.db*'):
        f.unlink()
    return results
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['reference','subject','report']: parser.add_argument(name,type=Path)
    parser.add_argument('--diagnose',action='store_true')
    parser.add_argument('--portable',action='store_true')
    args=parser.parse_args()
    pair=[x.resolve() for x in (args.reference,args.subject)]
    d=dict(reference=sha(pair[0].read_bytes()),subject=sha(pair[1].read_bytes()),os=os.name,
           portable=args.portable,steps=0,passed=0,cases=[],timing_ms={})
    with tempfile.TemporaryDirectory() as work:
        cwd=Path(work)
        (cwd/'dir').mkdir()
        (cwd/'dir'/'file').write_bytes(b'ok')
        if os.name!='nt':
            for src,dst in [('dir','alias'),('dir/file','link'),('absent','broken'),('loop','loop')]:
                os.symlink(src,cwd/dst)
        for label,steps in cases():
            a,b=[run(exe,cwd,steps,['-newline','\x1e'] if args.portable else []) for exe in pair]
            group=dict(name=label,steps=[],passed=True)
            for sql,left,right in zip(steps,a,b,strict=True):
                diff=[k for k in left[0] if left[0][k]!=right[0][k]]
                if label=='delay-measured':
                    d['timing_ms']=dict(reference=left[1]/1e6,subject=right[1]/1e6)
                    if min(left[1],right[1])<65000000:diff.append("delay")
                group['steps'].append(dict(sql_sha256=sha(sql.encode()),expected=left[0],actual=right[0],differences=diff))
                d['steps']+=1
                if diff:
                    group['passed']=False
                    if args.diagnose: print(label,diff,repr(left[2:])[:190],repr(right[2:])[:190])
            d['cases'].append(group)
            d['passed']+=group['passed']
    d['failed']=len(d['cases'])-d['passed']
    args.report.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
    print(d['passed'],len(d['cases']),d['steps'],d['timing_ms'])
    return bool(d['failed'])
if __name__=='__main__': raise SystemExit(main())
