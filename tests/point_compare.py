#!/usr/bin/env python3
"""Rowid seek differential. Compare direct runs, live transactions and reopens."""
from pathlib import Path
import tempfile,sys,json
from open_gaps import execute,info

def cases():
    ids=[4,8,-3,19,0,-8,3,111,200,9,2147483648,9007199254740993]
    for definition in [
        'k INTEGER PRIMARY KEY, label TEXT, v INT',
        'k INTEGER PRIMARY KEY DESC, label TEXT, v INT',
        'k INT PRIMARY KEY, label TEXT, v INT',
        'k INTEGER, label TEXT, v INT, PRIMARY KEY(k)',
        'k INTEGER PRIMARY KEY, label TEXT, v INT, rowid INTEGER DEFAULT 22',
    ]:
        ddl="CREATE TABLE t("+definition+");"
        seed=ddl+"INSERT INTO t(k,label,v) VALUES "+','.join(f"({k},'r{i}',{i%4})" for i,k in enumerate(ids))+";"
        for key in ('k','rowid','oid','_rowid_'):
            for op in (' = ',' IS ',' == '):
                for name,query in [
                    ('plain',f'SELECT k,label,v FROM t WHERE {key}{op}'),
                    ('qualified',f'SELECT x.* FROM main.t AS x WHERE x.{key}{op}'),
                    ('aggregate',f'SELECT count(*),sum(v) FROM t WHERE {key}{op}'),
                    ('reversed',f'SELECT label,k FROM t a WHERE '),
                    ('expr',f'SELECT k,v*2+1 FROM t WHERE {key}{op}'),
                ]:
                    statements=[]
                    for x in ('4','0','-3','6','2147483648','9007199254740993','9223372036854775807',"\'4\'",'NULL','4.0','?1'):
                        rhs=x+(op+key if name=='reversed' else '')+(' ORDER BY k LIMIT 2' if name=='expr' else '')
                        statements.append(query+rhs+';')
                    check='\n'.join(statements)
                    tag=f'{definition}-{key}-{op}-{name}'
                    yield tag,[seed+'\n'+check,check,'BEGIN;UPDATE t SET k=11 WHERE k=4;\n'+check+'\nROLLBACK;',check]
    for name,pred in [
        ('join','a JOIN t b ON a.k=b.k WHERE a.k=4'),
        ('truth','WHERE k IS TRUE'), ('not-truth','WHERE k IS FALSE'),('or','WHERE k=3 OR k=8'),('and','WHERE k=3 AND v>0'),('subquery','WHERE k=(SELECT max(k) FROM t)'),
        ('alias','AS a WHERE a.k=8'),('compound','WHERE k=8 UNION ALL SELECT * FROM t WHERE k=-3'),
        ('view','WHERE k IN (SELECT k FROM t WHERE k=-3)'),('false','WHERE k=8 AND 0'),
        ('range','WHERE k BETWEEN -3 AND 4'),('missing','WHERE k=12345'),('collation','WHERE k=4 COLLATE BINARY')
    ]:
        yield name,["create table t(k integer primary key,v text);insert into t values(8,'e'),(-3,'minus'),(3,'t'),(4,'f');",f"SELECT * FROM t {pred};"]
    yield 'without',["create table t(k integer primary key) without rowid;insert into t values(6),(2);","select * from t where k=2;"]
    yield 'after-replace',["create table t(k integer primary key,v text); insert into t values(100,'h'),(1,'b'),(3,'c');insert or replace into t values(1,'new');select * from t where k=1;","select * from t where k=1;"]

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
