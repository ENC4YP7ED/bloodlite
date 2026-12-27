#!/usr/bin/env python3
"""Exercise matching key prefixes, rowid limits and all-or-nothing fallback."""
from pathlib import Path
import tempfile,sys,json,random
from narrow_read import schema,cli

def cases():
    seed=random.Random(92055)
    for k,mode in enumerate(('','index','legacy','mixed','huge','utf16','wide','shuffle','computed','fragmented')):
        batches=[]
        for i,cols in enumerate(('id','*','id,g,tag','tag AS name,id AS code','t.x, t.id','rowid, _rowid_, oid,tag','x','t.*','x AS "q u",g,tag')):
            keys=[2,2,23,1,99,8888,9223372036854775807,0]+[seed.randrange(1,151) for _ in range(36)]
            keyname=['id','rowid','oid','_rowid_'][i%4]
            for prefix in (f'SELECT {cols} FROM t WHERE {keyname}=',f'select {cols} FROM t WHERE {keyname} /* value */ = '):
                sql='\n\t'.join(prefix+str(v).zfill(5)+';' for v in keys)
                batches.append((sql,[]))
        yield mode or 'main',schema([512,1024,4096][k%3],(41 if mode=='wide' else 227),mode),batches
    pre='SELECT id,x,tag FROM t WHERE id='
    batches=[]
    for n in (2,3,7,17,100,255,257,511,1000,4096,4097):
        batches.append(('\n'.join(pre+str((x*1069)%6000)+';' for x in range(n)),[]))
    for k in ('-1','1+1','1.0','0x2','1e2',"2 OR id=5","2 /* ok */","1;BEGIN; UPDATE t SET x=x+1 WHERE id=2; ROLLBACK;","9223372036854775808", "'2'", "1 UNION ALL SELECT id,x,tag FROM t WHERE id=5"):
        batches.append((''.join(pre+str(i)+';\n' for i in range(30))+pre+k+';\n'+pre+'2;',[]))
    yield 'limits',schema(4096,1600),batches
    yield 'unicode','CREATE TABLE t(id INTEGER PRIMARY KEY,"größe" TEXT, x BLOB);INSERT INTO t VALUES(2,\'weiß\',x\'0001\'),(5,\'çà\',NULL);',[
        ('\n'.join(f'SELECT "größe", x AS "重" FROM t WHERE id={i};' for i in (0,5,2,5,0,9)),flags) for flags in ([],['-json'],['-quote'],['-header','-csv'],['-nullvalue','?'],['-separator','***'])]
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
                for stage,(script,opts,stdin) in enumerate([(sql,flags,j%3!=0 or len(sql.encode())>=30000),('PRAGMA integrity_check;SELECT count(*) FROM t;',[],True)]):
                    x,y=cli(a,Path(l),script,opts,stdin),cli(b,Path(r),script,opts,stdin)
                    for key,v in x.items():
                        if v==y[key]:continue
                        print(group,sql[:90],stage,key,repr(v)[:90],repr(y[key])[:90])
                        issues.append(dict(stage=stage,key=key,expected=repr(v)[:512],actual=repr(y[key])[:512]))
            report.append(dict(group=group,sql=sql,flags=flags,issues=issues))
    total=len(report)
    hits=sum(not r['issues'] for r in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{total} exact point batches with reopen')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
