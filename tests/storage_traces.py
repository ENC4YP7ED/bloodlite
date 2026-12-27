"""Deterministic raw-file comparisons after each edit, each run in a fresh CLI."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path


def traces():
    for width in [512, 1024, 4096]:
        n=width//16*3
        rows=','.join(f"({k},'key-{k:06}',{k%31})" for k in range(1,n+1))
        for mode, extras in [("table",""),("auto"," unique")]:
            setup=f"pragma page_size={width};create table t(id integer primary key,v text{extras},y int);insert into t values {rows};"
            # One leaf near the left edge, another away from the boundary.
            for op,steps in [
                ("reuse",["delete from t where id=5;", "insert into t values(5,'key-000005',5);"]),
                ("update",["update t set y=42 where id=12;", "update t set y=-7 where id=15;"]),
                ("shrink",["update t set v='k' where id=8;", "update t set v='key-000008' where id=8;"]),
                ("scatter",["delete from t where id in (4,8,11);", "update t set v='longer value' where id=9;", "insert into t values(8,'key-000008',8);"]),
                ("edge",[f"delete from t where id={n};",f"insert into t values({n},'key-{n:06}',{n%31});"]),
                ("rename",["update t set v='key-000007a' where id=7;"]),
            ]:
                yield f"{width}-{mode}-{op}", [setup]+steps
        rows=','.join(f"({k},'key-{k:06}')" for k in range(1,n+1))
        yield f"{width}-bulk", [f"pragma page_size={width};create table t(id integer primary key,v text);insert into t values {rows};create index ix on t(v);","delete from t where id=9;","insert into t values(9,'key-000009');"]

        import random
        rng=random.Random(137*width)
        rows=','.join(f"({k},'key-{k:06}',{k%31})" for k in range(1,n+1))
        setup=f"pragma page_size={width};create table t(id integer primary key,v text unique,y int);insert into t values {rows};"
        for idx in range(3):
            key=rng.randint(2,n-2)
            batch=[setup, f"update t set y=55 where id={key};", f"delete from t where id={key};",
                   f"insert into t values({key},'key-{key:06}',{key%31});",
                   f"update t set v='key-{key:06}a' where id={key};"]
            yield f"{width}-random-{idx}",batch
        # Divider records for this deterministic insertion sequence.
        for divider in {512:(27,53,76),1024:(54,106,150),4096:(208,407,578)}[width]:
            yield f"{width}-divider-{divider}", [setup,f"delete from t where id={divider};", f"insert into t values({divider},'key-{divider:06}',{divider%31});"]
        for cycle in range(2):
            keys=rng.sample(range(3,n-3),6)
            ops=[setup]
            for k in keys:
                if cycle==0:
                    ops.extend([f"delete from t where id={k};",
                                f"insert into t values({k},'key-{k:06}',{k%31});"])
                else:
                    ops.extend([f"update t set v='x{k}' where id={k};",
                                f"update t set v='key-{k:06}' where id={k};"])
            yield f"{width}-churn-{cycle}", ops
        yield f"{width}-move-index", [setup, "update t set v='aaa' where id=13;", "update t set v='key-000013' where id=13;"]
        yield f"{width}-tail", [setup,"insert into t values(NULL,'tail-record',5);", "delete from t where v='tail-record';"]
        yield f"{width}-prefix", [setup,"delete from t where id in (4,8);","insert into t values(0,'first',3);"]


def run(exe,path,sql):
    r=subprocess.run([exe,str(path),sql],capture_output=True,timeout=30)
    return r.returncode,r.stdout,r.stderr


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('oracle')
    parser.add_argument('subject')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    report={}
    for name,batch in traces():
        with tempfile.TemporaryDirectory() as work:
            ref,db=[Path(work)/f'{x}.db' for x in ('ref','subject')]
            results=[]
            for sql in batch:
                a=run(args.oracle,ref,sql)
                b=run(args.subject,db,sql)
                r=ref.read_bytes() if ref.exists() else b''
                s=db.read_bytes() if db.exists() else b''
                bad=[]
                if a!=b or a[0]!=0:bad.append("cli")
                offset=None
                if r!=s:
                    bad.append("db")
                    offset=next((k for k,(u,v) in enumerate(zip(r,s)) if u!=v),min(len(r),len(s)))
                if run(args.oracle,db,"pragma integrity_check;")!=(0,b"ok\n",b""):bad.append("integrity")
                verify="select count(*),sum(id),sum(length(v)) from t;"
                expected=run(args.oracle,ref,verify)
                if expected[0] or expected!=run(args.subject,db,verify):bad.append("reopen")
                results.append(dict(sql=sql[:180],failed=bad,first_diff=offset,oracle=sha(r),subject=sha(s),stderr=b[2][:250].decode(errors='replace')))
            report[name]=results
            failures=[(i,r['failed'],r['first_diff']) for i,r in enumerate(results) if r['failed']]
            if failures:print(name,failures)
    if args.report:args.report.write_text(json.dumps(report,indent=2))
    steps=[r for t in report.values() for r in t]
    passed=sum(not r['failed'] for r in steps)
    complete=sum(all(not r['failed'] for r in t) for t in report.values())
    print(f'{passed}/{len(steps)} steps and {complete}/{len(report)} traces exact')
    return int(passed!=len(steps))


if __name__=='__main__':
    raise SystemExit(main())
