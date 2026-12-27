#!/usr/bin/env python3
"""Exercise direct rowid projection batches and all-or-nothing fallback."""
from pathlib import Path
import tempfile,sys,json,random
from narrow_read import schema,cli

def cases():
    seed=random.Random(22241)
    opts=[[],['-header','-csv'],['-separator',':'],['-json'],['-quote'],['-readonly','-list'],['-header','-column']]
    for k,mode in enumerate(('','index','legacy','mixed','huge','utf16','wide','shuffle','computed','fragmented')):
        batches=[]
        for i,cols in enumerate(('id','*','id,g,tag','tag AS name,id AS code','t.x, t.id','rowid, _rowid_, oid,tag','x','t.*','x AS "q u",g,tag')):
            keys=[2,2,23,1,99,8888]+[seed.randrange(1,151) for _ in range(8)]
            keyname=['id','rowid','oid','_rowid_'][i%4]
            batches.append(('\n'.join(f'SELECT {cols} FROM t WHERE {keyname}={v};' for v in keys),opts[i%len(opts)]))
        yield mode or 'main',schema([512,1024,4096][k%3],(41 if mode=='wide' else 227),mode),batches
    a='SELECT id,x,tag FROM t WHERE id=2;'
    suffixes=[
        'SELECT id,x,tag FROM t WHERE id=-1;','SELECT id,x,tag FROM t WHERE id=0x5;',
        'SELECT id,x,tag FROM t WHERE id=0002;','SELECT id,x,tag FROM t WHERE id=9223372036854775808;',
        'SELECT id,x,tag FROM t WHERE id=5.0;','SELECT id,x,tag FROM t WHERE id=1e2;',
        'SELECT id,x,tag FROM t WHERE id=5 LIMIT 0;','SELECT id,x,tag FROM t WHERE id=5 OR id=2;',
        'SELECT id,x,tag FROM t WHERE oid=008;','SELECT * FROM t WHERE id=2;',
        'SELECT id,x,tag FROM t WHERE g=2;','SELECT id,x,tag FROM t WHERE id==5;',
        'SELECT id,x,tag FROM t WHERE id=5; DELETE FROM t WHERE id=2;',
        "SELECT id,x,tag FROM t WHERE id='5';", 'SELECT no_such FROM t WHERE id=5;',
        'SELECT id,x,tag FROM t WHERE id=5; BEGIN; DELETE FROM t; ROLLBACK;'
    ]
    yield 'fallback',schema(4096,185),[a+b+a for b in suffixes]
    yield 'shadow', "CREATE TABLE t(id INTEGER PRIMARY KEY,rowid INTEGER,x TEXT); INSERT INTO t VALUES(2,7,'ok'),(3,7,'dup');",[
        'SELECT id FROM t WHERE rowid=7;SELECT id FROM t WHERE rowid=3;',
        'SELECT x FROM t WHERE id=2;SELECT x FROM t WHERE id=3;']
    yield 'different',schema(512,65)+'CREATE TABLE u(id INTEGER PRIMARY KEY,x INTEGER,tag TEXT);INSERT INTO u VALUES(2,8,\'two\');',[a+a.replace('FROM t','FROM u')+a]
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
    print(f'{hits}/{total} exact point batches with reopen')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
