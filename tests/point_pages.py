#!/usr/bin/env python3
"""Compare read-only point batches byte-for-byte, including mixed fallback scripts."""
from pathlib import Path
import tempfile,subprocess,sys,json

def seed(width,n):
    begin=f'PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,label TEXT,n REAL,p BLOB);'
    keys=[-9223372036854775808,-65723,-5,0]+[k*3+1 for k in range(n)]+[9223372036854775807]
    rows=','.join(f"({k},'値-{j:06d}',{j%23},X'0000ff')" for j,k in enumerate(keys))
    return begin+'INSERT INTO t VALUES '+rows+';',keys

def scenarios():
    for width,n in [(512,5000),(1024,1800),(4096,10000),(8192,900),(65536,80)]:
        schema,keys=seed(width,n)
        targets=[keys[0],keys[1],-6,-5,0,1,2,keys[n//3],keys[n-1],keys[-2],keys[-1]-1,keys[-1]]
        points=[f"SELECT k,label,n,hex(p) FROM t WHERE k={k};" for k in targets]
        yield f'page-{width}',schema,[(s,[],False) for s in points]+[
            ('\n'.join(reversed(points))*2,[],False),
            (' '.join(points),['-header','-csv'],False),
            (' '.join(points),['-json'],False),
            ('\n'.join(points),['-readonly','-quote'],False),
            (points,[],True),
            ("SELECT x.label,x.n FROM main.t AS x WHERE 1=x.k;",[],False),
            ("SELECT length(label),k*3 FROM t WHERE _rowid_ IS 4 ORDER BY k LIMIT 1;",[],False),
            ("SELECT rowid,quote(n) FROM t WHERE oid=-5;",[],False),
            ("SELECT count(*),sum(n),max(k) FROM t WHERE k=0;",[],False),
            ('SELECT count(*) FROM t WHERE k=2;',[],False)]
    schema,_=seed(512,120)
    for name,suffix in [
        ('index',"CREATE INDEX tn ON t(n,label);"),
        ('two',"CREATE TABLE other(z INTEGER PRIMARY KEY,b TEXT); INSERT INTO other VALUES(1,'x'),(0,'y');"),
        ('overflow',"UPDATE t SET label=printf('%024000d',7),p=zeroblob(6000) WHERE k IN (1,4,7);"),
        ('legacy',"ALTER TABLE t ADD COLUMN flag TEXT DEFAULT 'old';"),
        ('fragmented',"DELETE FROM t WHERE k BETWEEN 10 AND 200;UPDATE t SET label='tiny' WHERE k=4;"),
        ('computed',"ALTER TABLE t ADD COLUMN v AS (n+1);"),
        ('empty','DELETE FROM t;')]:
        probes=[("SELECT quote(label),length(p) FROM t WHERE k=1;",[],False),
                ("SELECT *,hex(p) FROM t WHERE k=4;SELECT * FROM t WHERE k=1;SELECT k,length(label) FROM t WHERE k=4;",[],False),
                ("SELECT k FROM t WHERE k=19;",[],False),
                ("SELECT * FROM t WHERE k=-9223372036854775808;",[],False)]
        if name=='two':probes.append(("SELECT b FROM other WHERE z=0;SELECT k FROM t WHERE k=-5;SELECT b FROM other WHERE z=0;",[],False))
        yield name,schema+suffix,probes
    schema,_=seed(4096,15)
    for key in ["INT PRIMARY KEY","INTEGER PRIMARY KEY DESC","INTEGER PRIMARY KEY"]:
        change=schema.replace('INTEGER PRIMARY KEY',key)
        yield key,change,[(f'SELECT k,label,n FROM t WHERE {pred};',[],False) for pred in [
            'rowid=1','k=1','k IS TRUE','k IN (1,4)','k=1 OR k=4','k=4 AND n>0','k=(SELECT max(k) FROM t)',
            "k='4'",'k=4.0','k=?','k=NULL','k=4 COLLATE BINARY','k=0x4','4=k','k=+4','k==4','k IS 0']]
    for encoding in ['UTF-16be','UTF-16le']:
        yield encoding,f"PRAGMA encoding='{encoding}';"+schema,[('SELECT * FROM t WHERE k=7;',[],False)]
    yield 'mixed',schema,[
        ("SELECT k FROM t WHERE k=4; SELECT count(*) FROM t;",[],False),
        ("SELECT k FROM t WHERE k=4; SELECT k FROM t WHERE k=7 UNION SELECT k FROM t WHERE k=4;",[],False),
        ("SELECT (SELECT count(*) FROM t) FROM t WHERE k=1;",[],False),
        ("SELECT a.k,b.k FROM t a JOIN t b ON b.k=a.k+3 WHERE a.k=4;",[],False),
        ("BEGIN;UPDATE t SET n=n+1 WHERE k=4;SELECT n FROM t WHERE k=4;ROLLBACK;",[],False),
        ("SELECT k FROM t WHERE k=1;UPDATE t SET label='changed' WHERE k=4;SELECT k,label FROM t WHERE k=4;",[],False),
        (['SELECT k FROM t WHERE k=1;', 'SELECT count(*) FROM t;'],[],True),
        (['SELECT k FROM t WHERE k=1;', "UPDATE t SET label='new' WHERE k=4;",'SELECT label FROM t WHERE k=4;'],[],True),
        (".mode quote\nSELECT * FROM t WHERE k=1;",[],False),
        ("SELECT k FROM t WHERE k=1;\nSELECT badcol FROM t WHERE k=1;",[],False),
        ("SELECT k FROM t WHERE k=1;\nSELECT abs(-9223372036854775808) FROM t WHERE k=1;",[],False),
        ("SELECT k FROM t WHERE k=1;\nDELETE FROM t WHERE k=7;",[],False),
        ("SELECT k FROM t WHERE k=1; DROP TABLE t;",[],False)]
    yield 'without',schema.replace('p BLOB);','p BLOB) WITHOUT ROWID;'),[('SELECT label FROM t WHERE k=4;',[],False)]
    yield 'shadowed',"CREATE TABLE t(rowid INT,k INTEGER PRIMARY KEY,label TEXT); INSERT INTO t VALUES(2,7,'a'),(7,2,'b');",[(f'SELECT * FROM t WHERE {k}=7;',[],False) for k in ['rowid','k','oid','_rowid_']]
def run(exe,d,sql,flags=(),args=False):
    p=subprocess.run([exe,*flags,'test.db',*(sql if args else [])],cwd=d,input=b'' if args else (sql+'\n').encode(),capture_output=True,timeout=20)
    return dict(status=p.returncode,out=p.stdout,err=p.stderr,files={f.name:f.read_bytes() for f in d.iterdir() if f.is_file()})
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    report=[]
    for group,setup,cases in scenarios():
        with tempfile.TemporaryDirectory() as tmp:
            initial=run(a,Path(tmp),setup)
            assert not initial['err'] and not initial['status'],(group,initial['err'])
            image=initial['files']['test.db']
        for sql,flags,args in cases:
            issues=[]
            with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
                for d in (l,r):(Path(d)/'test.db').write_bytes(image)
                for i,(query,opts,framed) in enumerate([(sql,flags,args),("PRAGMA integrity_check;SELECT count(*) FROM sqlite_schema;",[],False)]):
                    x,y=run(a,Path(l),query,opts,framed),run(b,Path(r),query,opts,framed)
                    for k,v in x.items():
                        if v==y[k]:continue
                        print(group,str(sql)[:120],i,k,repr(v)[:90],repr(y[k])[:90])
                        issues.append(dict(step=i,key=k,expected=repr(v)[:512],actual=repr(y[k])[:512]))
            report.append(dict(group=group,sql=sql,flags=flags,args=args,issues=issues))
    total=len(report)
    hits=sum(not r['issues'] for r in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{total} exact file-backed point and fallback cases')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
