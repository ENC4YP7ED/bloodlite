#!/usr/bin/env python3
"""Compare streaming aggregates, bounded sorts and fallback paths on real files."""
from pathlib import Path
import tempfile,sys,subprocess,json,random
def schema(width,n,mode=''):
    r=random.Random(938947)
    prefix=f"PRAGMA page_size={width};"
    if mode=='utf16':prefix+="PRAGMA encoding='UTF-16be';"
    if mode=='vacuum':prefix+="PRAGMA auto_vacuum=FULL;"
    ddl='CREATE TABLE t(id INTEGER PRIMARY KEY,g INTEGER,x INTEGER,tag TEXT, payload BLOB);'
    rows=[]
    for i in range(n):
        k=i*3-31
        if mode=='huge' and i in (0,n-1):k=-(1<<63) if i==0 else (1<<63)-1
        g='NULL' if i%11==1 else str(i%7-3)
        x='NULL' if i%13==2 else str(r.randrange(-20,21))
        if mode=='mixed' and i%7==3:x=['12.25',"'alpha'","X'4143'"][(i//7)%3]
        if mode=='overflow' and i in (0,1):x=['9223372036854775807','90'][i]
        if mode=='huge':x=str([-1,-130,-30001,-10000000,-900000012345,0,1,1<<42,1<<53][i%9])
        payload='zeroblob(4739)' if mode=='wide' else "X'090A'"
        rows.append(f"({k},{g},{x},'it''s-α-{i%101:03d}',{payload})")
    if mode=='shuffle':r.shuffle(rows)
    tail={'index':'CREATE INDEX gx ON t(g,x);','fragmented':'DELETE FROM t WHERE id%3=2 AND id%7=0;',
          'computed':'ALTER TABLE t ADD COLUMN v AS (x+1);','legacy':'ALTER TABLE t ADD COLUMN extra INT DEFAULT 15;',
          'view':'CREATE VIEW v AS SELECT * FROM t;','trigger':'CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT 1; END;'}.get(mode,'')
    return prefix+ddl+('INSERT INTO t VALUES '+','.join(rows)+';' if n else '')+tail

BASICS=[
    'SELECT count(*) FROM t;',
    'SELECT count(g),count(x),sum(g),max(x),min(x),sum(x) FROM t;',
    'SELECT min(id),max(rowid),sum(_rowid_),count(oid) FROM t;',
    'SELECT g,count(*),sum(x),min(x),max(id) FROM t GROUP BY g ORDER BY g;',
    'SELECT g,count(x),sum(id) FROM t GROUP BY 1 ORDER BY 1 DESC NULLS FIRST LIMIT 6 OFFSET 1;',
    'SELECT g,count(*),sum(x) FROM t WHERE x<0 GROUP BY g;',
    'SELECT id,x FROM t ORDER BY x DESC,id LIMIT 20;',
    'SELECT id,tag FROM t ORDER BY g,x DESC NULLS FIRST LIMIT 17 OFFSET 2;',
    'SELECT id,tag,g,x FROM t WHERE x>=0 ORDER BY x,id DESC LIMIT 10;',
    'SELECT id,tag,g,x FROM t ORDER BY g DESC NULLS FIRST, x NULLS LAST, id DESC LIMIT 11;',
    'SELECT count(*),sum(x) FROM t WHERE x<>-3;',
    'SELECT count(*) FROM t WHERE x>500;',
    'SELECT id,x,tag FROM t ORDER BY x LIMIT 1 OFFSET 10000;',
    'SELECT count(*),min(x) FROM t HAVING count(*)>1;',
    'SELECT DISTINCT g FROM t ORDER BY g DESC LIMIT 7;',
    'SELECT id,tag FROM t ORDER BY tag DESC,id LIMIT 3;',
    'SELECT * FROM t ORDER BY x DESC,id LIMIT 2;',
]
def cases():
    for width,n in [(512,0),(512,1),(512,3600),(1024,141),(2048,241),(4096,10000),(8192,981),(65536,2850)]:
        yield f'page-{width}-{n}',schema(width,n),BASICS
    for mode in ('huge','shuffle','wide','index','computed','legacy','utf16','vacuum','mixed','overflow','fragmented','view','trigger'):
        extra={'computed':['SELECT g,sum(v) FROM t GROUP BY g;'],'legacy':['SELECT sum(extra) FROM t;'],
               'view':['SELECT id,tag FROM v ORDER BY x LIMIT 3;']}.get(mode,[])
        yield mode,schema(1024,119,mode),BASICS+extra
    more=[]
    for op in ('<','<=','>','>=','=','==','!=','<>'):
        for rhs in ('0','-15','NULL','1.75',"'2'"):
            more.append(f"SELECT count(*),sum(x),max(g) FROM t WHERE g{op}{rhs};")
            more.append(f"SELECT id,g,x FROM t WHERE x{op}{rhs} ORDER BY g DESC,x ASC LIMIT 7 OFFSET 5;")
    more += [
        'SELECT a.g AS segment,SUM(a.x) AS total FROM main.t AS a GROUP BY segment ORDER BY segment;',
        'SELECT g,COUNT(*) AS n FROM t GROUP BY 1 ORDER BY n DESC,1 LIMIT 3;',
        'SELECT count(DISTINCT g),sum(x) FILTER(WHERE g>1) FROM t;',
        'SELECT sum(x+1) FROM t;','SELECT rowid,tag FROM t ORDER BY rowid DESC LIMIT 3;',
        'SELECT sum(x) FROM t WHERE g=2 OR x=1;','SELECT sum(x) FROM t WHERE g IS NULL;',
        'SELECT count(*) FROM t WHERE g IN (1,2);','SELECT count(*) FROM t WHERE g BETWEEN 0 AND 2;',
        'SELECT count(*) FROM t WHERE g=1 LIMIT 0;','SELECT count(*) FROM t LIMIT 1 OFFSET 1;',
        'SELECT count(*) FROM t UNION ALL SELECT sum(g) FROM t;',
        'SELECT sum(x) FROM t;SELECT count(*) FROM t;',
        'SELECT max(a.x) FROM t a,t b WHERE a.g=b.g;',
        'SELECT max(x) FROM (SELECT * FROM t WHERE g=1);',
        'SELECT id FROM t ORDER BY x LIMIT -1 OFFSET 400;',
        'SELECT sum(missing) FROM t;','SELECT count(*) FROM missing;',
        'SELECT count(*) FROM t; UPDATE t SET x=x WHERE id=2; SELECT count(*) FROM t;',
        'SELECT sum(x) FROM t LIMIT NULL;','SELECT count(*) FROM t WHERE x=?;',
        'SELECT count(*) FROM t WHERE g=1 GROUP BY g ORDER BY g;',
        'SELECT id AS a,x AS b FROM t ORDER BY 2 DESC,1 LIMIT 10 OFFSET 1;',
        'SELECT id FROM t ORDER BY abs(x-1) DESC LIMIT 8;',
        'SELECT row_number() OVER (ORDER BY x) FROM t ORDER BY g LIMIT 1;',
    ]
    yield 'other',schema(4096,75),more
    bad='abs(-9223372036854775808)'
    group_queries=[]
    for order in ['',' ORDER BY g',' ORDER BY g DESC',' ORDER BY g ASC NULLS LAST',' ORDER BY g DESC NULLS FIRST',
                  ' ORDER BY sum(x)',' ORDER BY g,g',' ORDER BY g COLLATE NOCASE']:
        for tail in ('',' LIMIT 1',' LIMIT 2 OFFSET 1',' LIMIT 3'):
            group_queries.append(f'SELECT g,sum(CASE g WHEN 3 THEN {bad} ELSE x END) FROM t GROUP BY g{order}{tail};')
    yield 'prefix','CREATE TABLE t(g,x);INSERT INTO t VALUES(1,1),(2,2),(3,3),(4,4);',group_queries
    for opt in [['-header','-csv'],['-quote'],['-json'],['-column','-header'],['-readonly','-list'],['-separator',':']]:
        yield 'mode',schema(512,39),[(s,opt) for s in BASICS[:10]]
def cli(exe,d,sql,flags,stdin=True):
    p=subprocess.run([exe,*flags,'test.db',*(() if stdin else (sql,))],cwd=d,
                     input=(sql+'\n').encode() if stdin else b'',capture_output=True,timeout=10)
    return dict(status=p.returncode,out=p.stdout,err=p.stderr,files={f.name:f.read_bytes() for f in d.iterdir() if f.is_file()})
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    report=[]
    for group,setup,queries in cases():
        with tempfile.TemporaryDirectory() as d:
            base=cli(a,Path(d),setup,[])
            assert base['status']==0 and not base['err'],(group,base['err'])
            image=base['files']['test.db']
        for j,q in enumerate(queries):
            sql,flags=(q,[]) if isinstance(q,str) else q
            issues=[]
            with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
                for d in (l,r):(Path(d)/'test.db').write_bytes(image)
                for stage,(script,opts,stdin) in enumerate([(sql,flags,j%3!=0),('PRAGMA integrity_check;SELECT count(*) FROM t;',[],True)]):
                    x,y=cli(a,Path(l),script,opts,stdin),cli(b,Path(r),script,opts,stdin)
                    for key,v in x.items():
                        if v==y[key]:continue
                        print(group,sql,stage,key,repr(v)[:90],repr(y[key])[:90])
                        issues.append(dict(stage=stage,key=key,expected=repr(v)[:512],actual=repr(y[key])[:512]))
            report.append(dict(group=group,sql=sql,flags=flags,issues=issues))
    total=len(report)
    hits=sum(not r['issues'] for r in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{total} exact narrow-read and fallback cases')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
