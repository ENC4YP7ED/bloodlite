#!/usr/bin/env python3
"""Check rowid self-join elimination, arithmetic and general-executor fallbacks."""
from pathlib import Path
import tempfile,sys,json
from narrow_read import schema,cli

def cases():
    direct=[]
    for op in ('a.id=b.id','b.id==a.id','a.id IS b.id','a.rowid=b.rowid','a.id=b.rowid'):
        for tail in ('',' WHERE a.id>15',' WHERE b.x<=12',' WHERE a.g=3',' WHERE a.x>500'):
            for proj in ['count(*),sum(a.x+b.x)','count(a.g),sum(a.x-b.g),max(b.id),min(a.x)',
                         'count(a.g+b.x),sum(a.id+b.g),min(a.x-b.x),max(a.x+b.g)']:
                direct.append(f'SELECT {proj} FROM t a JOIN t b ON {op}{tail};')
    for key in ('a.g','b.g'):
        for order in ['',' ORDER BY 1',' ORDER BY 1 DESC',' ORDER BY 1 ASC NULLS LAST LIMIT 3 OFFSET 1']:
            for join in ('ON a.id=b.id','USING(id)'):
                direct.append(f'SELECT {key}, count(*),sum(a.x+b.x),max(b.id),min(a.g) FROM main.t AS a INNER JOIN t AS b {join} GROUP BY {key}{order};')
    for width,n in [(512,101),(4096,1000),(65536,77)]:
        yield f'rowid-{width}',schema(width,n),direct
    shared=[
        'SELECT count(*),sum(x.x+y.x),max(y.x),min(x.id) FROM t x JOIN t y ON y.id=x.id;',
        'SELECT count(*),sum(x.x-y.g),count(y.x+x.g) FROM t x INNER JOIN t y ON x.id=y.id WHERE y.id>=0;',
        'SELECT y.g,max(x.g+y.x),count(*),sum(x.x) FROM t x JOIN t y USING(id) GROUP BY y.g ORDER BY 1 DESC;',
        'SELECT count(*),sum(y.id-x.id) FROM t x JOIN t y ON y.id=x.id WHERE x.id>15;',
        'SELECT min(x+g),max(x-g),count(x+g),sum(x+g) FROM t;',
        'SELECT x.id,y.g FROM t x JOIN t y ON x.id=y.id ORDER BY y.g DESC,x.id LIMIT 9;',
    ]
    for m in ['overflow','mixed','wide','index','computed','legacy','utf16','vacuum','fragmented','shuffle']:
        yield m,schema(1024,73,m),shared
    seed="CREATE TABLE t(id INTEGER PRIMARY KEY,g INTEGER,x INTEGER,tag TEXT);"
    for label,values in [
        ('max','(1,1,9223372036854775807,NULL),(2,NULL,NULL,NULL)'),
        ('min','(1,1,-9223372036854775808,NULL),(2,0,NULL,NULL)'),
        ('partial','(1,0,1,NULL),(2,1,9223372036854775807,NULL),(3,1,1,NULL)'),
        ('negative','(-9223372036854775808,-1,0,NULL),(-1,NULL,8,NULL),(0,NULL,5,NULL),(9223372036854775807,1,-9,NULL)'),
        ('nulls','(1,NULL,NULL,NULL),(2,NULL,NULL,NULL),(3,NULL,NULL,NULL)'),
        ('text','(1,2,2.5,NULL),(2,8,2.0,NULL),(3,2,3.75,NULL)')]:
        yield label,seed+'INSERT INTO t VALUES '+values+';',shared+[
            'SELECT sum(a.x),sum(b.x),count(*) FROM t a JOIN t b ON a.id=b.id;',
            'SELECT a.g,sum(a.x),count(b.x) FROM t a JOIN t b ON a.id=b.id GROUP BY a.g ORDER BY 1;',
            'SELECT count(*),min(a.x-b.g),max(b.g-a.x),sum(a.g+b.x) FROM t a JOIN t b ON a.id=b.id;',
            'SELECT sum(a.id-b.id),count(a.x-b.g),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id;']
    yield 'empty',seed,shared
    yield 'fallback',schema(4096,24)+'CREATE TABLE other(id INTEGER PRIMARY KEY,x INTEGER); INSERT INTO other VALUES(2,7);',[
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN other b ON a.id=b.id;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id AND b.g=1;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=a.id;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.g=b.g;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.x;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id+1;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id, other c;',
        'SELECT count(*),sum(a.x+b.x) FROM t a LEFT JOIN t b ON a.id=b.id;',
        'SELECT count(*),sum(a.x+b.x) FROM t a LEFT JOIN t b ON a.id=b.g;',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b USING(g);',
        'SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id WHERE a.x=1 OR b.x=4;',
        'SELECT x FROM t a JOIN t b ON a.id=b.id ORDER BY a.id LIMIT 1;',
        'SELECT sum(a.x+b.missing) FROM t a JOIN t b ON a.id=b.id;',
        'SELECT sum(a.x+b.x) FROM t a JOIN t b ON a.id=b.id;UPDATE t SET x=x;']
    shadow=seed.replace('tag TEXT','rowid INTEGER')+'INSERT INTO t VALUES (1,1,10,7),(2,1,20,7),(3,1,30,7);'
    yield 'shadowed',shadow,['SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.rowid=b.rowid;']
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    report=[]
    for group,setup,queries in cases():
        with tempfile.TemporaryDirectory() as d:
            base=cli(a,Path(d),setup,[])
            assert base['status']==0 and not base['err'],(group,base['err'])
            image=base['files']['test.db']
        for j,sql in enumerate(queries):
            issues=[]
            with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
                for d in (l,r):(Path(d)/'test.db').write_bytes(image)
                for stage,(script,opts,stdin) in enumerate([(sql,['-header','-csv'] if j%5==1 else [],j%3!=0),('PRAGMA integrity_check;SELECT count(*) FROM t;',[],True)]):
                    x,y=cli(a,Path(l),script,opts,stdin),cli(b,Path(r),script,opts,stdin)
                    for key,v in x.items():
                        if v==y[key]:continue
                        print(group,sql,stage,key,repr(v)[:90],repr(y[key])[:90])
                        issues.append(dict(stage=stage,key=key,expected=repr(v)[:512],actual=repr(y[key])[:512]))
            report.append(dict(group=group,sql=sql,issues=issues))
    total=len(report)
    hits=sum(not r['issues'] for r in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{total} exact self-join and fallback cases')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
