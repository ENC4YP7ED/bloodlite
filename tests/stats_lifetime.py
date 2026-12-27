#!/usr/bin/env python3
"""Planner lifetime, manual statistics, schema reload, transactions and reopen."""
import sys, tempfile, json
from pathlib import Path
from open_gaps import execute, info

def cases():
    setup="create table t(a,b,c);create index ta on t(a);create index tb on t(b);analyze;"
    seed="insert into sqlite_stat1 values('t','ta','1000 1'),('t','tb','1000 900');"
    swap="update sqlite_stat1 set stat=case idx when 'ta' then '1000 900' else '1000 1' end;"
    reload="analyze sqlite_schema;"
    qp="explain query plan select * from t where a=1 and b=1;"
    close="select * from sqlite_stat1 order by rowid;"+qp
    for mode in ('on','off'):
        intro='.explain '+mode+'\n'
        for change,dml in [('insert',seed),('update',swap),('delete','delete from sqlite_stat1;'),
                           ('replace',"replace into sqlite_stat1(rowid,tbl,idx,stat) values(1,'t','ta','1000 999'),(2,'t','tb','1000 1');")]:
            base=setup if change=='insert' else setup+seed+reload
            for name,extra in [
                ('plain',''),('schema',reload),('master','analyze sqlite_master;'),('qual','analyze main.sqlite_schema;'),
                ('index','analyze tb;'),('table','analyze t;'),('all','analyze;'),('reindex','reindex;'),
                ('vacuum','vacuum;'),('ddl','create table s(x);drop table s;'),
                ('rollback','begin;rollback;'),('reload-rollback','begin;'+reload+'rollback;'),
                ('savepoint','savepoint x;rollback to x;release x;'),
                ('reload-savepoint','savepoint x;'+reload+'rollback to x;release x;'),
                ('commit','begin;commit;'),('unrelated','insert into t values(3,4,5);'),
            ]:
                yield f'{mode}-{change}-{name}',[intro+base+qp+dml+qp+extra+close,intro+close]
            for name,wrapper in [('transaction','begin;@rollback;'),('savepoint','savepoint s;@rollback to s;release s;')]:
                for suffix,action in [('edit',dml+qp),('with-reload',dml+reload+qp)]:
                    yield f'{mode}-{change}-{name}-{suffix}',[intro+base+qp+wrapper.replace('@',action)+close,intro+close]

    # Reopen starts with on-disk statistics only. In-session refreshes may
    # retain the old cardinality while forgetting deleted key distributions.
    for n in (3,10,50,100,500,1000,3900,55000):
        for indexes in (0,1,2):
            ddl="create table t(a,b,c);"+"create index ta on t(a);"*(indexes>0)+"create index tb on t(b);"*(indexes>1)+"analyze;"
            records=[f"('t','{k}','{n} 1')" for k in ['ta','tb'][:indexes]]
            plain=f"('t',null,'{n}')"
            for variant,rows in [('table',[plain]),('full',records),('one',records[:1])]:
                if not rows or (len(records)<2 and variant=='one'): continue
                add="insert into sqlite_stat1 values"+','.join(rows)+";"
                plan="explain query plan select * from t not indexed;"
                for action,edit in [('wipe','delete from sqlite_stat1;'),('keep','')]:
                    script=ddl+add+plan+reload+plan+edit+plan+reload+plan
                    yield f'count-{n}-{indexes}-{variant}-{action}',['.explain off\n'+script,'.explain off\n'+plan]

def main():
    a,b=map(lambda p:str(Path(p).resolve()),sys.argv[1:3])
    reports=[]
    for label,steps in cases():
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            report={"name":label,"steps":steps,"differences":[]}
            for i,sql in enumerate(steps):
                left=execute(a,Path(l),sql);right=execute(b,Path(r),sql)
                if left==right:continue
                for field in sorted(set(left)|set(right)):
                    x,y=left.get(field),right.get(field)
                    if x==y:continue
                    offset=next((k for k,(u,v) in enumerate(zip(x or b"",y or b"")) if u!=v),min(len(x or b""),len(y or b"")))
                    report["differences"].append(dict(step=i,field=field,first_byte=offset,expected=info(x),actual=info(y)))
            reports.append(report)
            if report["differences"]: print(label,",".join(sorted(set(x["field"] for x in report["differences"]))) or "match")
    matched=sum(not r["differences"] for r in reports)
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports),passed=matched,cases=reports),indent=2)+"\n")
    print(f"{matched}/{len(reports)} match")
    return int(matched!=len(reports))
if __name__=="__main__":raise SystemExit(main())
