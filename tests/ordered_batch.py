#!/usr/bin/env python3
"""Exercise batches of independent ordered reads and all-or-nothing fallback."""
from pathlib import Path
import tempfile,sys,json,random
from narrow_read import schema,cli

def cases():
    modes=['','utf16','mixed','index','legacy','computed','fragmented','shuffle','overflow','huge','wide']
    seed=random.Random(27761)
    for k,mode in enumerate(modes):
        queries=[]
        for j in range(10):
            base=[]
            col=['g','x'][j%2]
            for i in range(2+j%5):
                asc=seed.choice(['ASC','DESC','ASC NULLS LAST','DESC NULLS FIRST'])
                more=seed.choice(['',',id DESC',',tag DESC,id',',id ASC',',tag ASC',',g DESC,id'])
                n=seed.randrange(1,25)
                where=seed.choice(['',f' WHERE {col}>=0',f' WHERE {col}<-2',' WHERE id>5',f' WHERE {col}<>1'])
                cols=seed.choice(['id,g,x,tag','tag,id,x','id','t.*','x AS value,tag AS s','rowid,tag'])
                base.append(f'SELECT {cols} FROM t{where} ORDER BY {col} {asc}{more} LIMIT {n} OFFSET {i};')
            queries.append(('\n'.join(base),[[],['-header','-csv'],['-quote'],['-readonly','-list'],['-json']][j%5]))
        yield mode or 'main',schema([512,1024,4096][k%3],(41 if mode=='wide' else 227),mode),queries
    a='SELECT id,x,tag FROM t ORDER BY x ASC NULLS LAST,tag DESC LIMIT 9;'
    b='SELECT id,tag FROM t WHERE x<0 ORDER BY x DESC,id LIMIT 11;'
    for k in (0,1,2,18,2049):
        choices=[a+b, b+a, a+a+b+b, a+' -- line\n'+b, a+'/* gap */'+b, a+';'+b,
                 a+'SELECT id FROM t ORDER BY g LIMIT 1;',a+'SELECT x+1 FROM t ORDER BY x LIMIT 5;',
                 a+'SELECT id FROM t ORDER BY x LIMIT 0;',a+'SELECT y FROM t ORDER BY x LIMIT 4;',
                 a+'SELECT tag FROM t ORDER BY x,tag COLLATE NOCASE LIMIT 7;',
                 a+'SELECT id FROM t ORDER BY x LIMIT 2+3;',a+'DELETE FROM t WHERE id=2;'+b,
                 a+'BEGIN;UPDATE t SET x=x-1 WHERE id<0;ROLLBACK;'+b,
                 a+'SELECT count(*) FROM t;',a+'SELECT id FROM t ORDER BY x LIMIT 4;PRAGMA integrity_check;',
                 a+'SELECT rowid,tag FROM t ORDER BY x,tag DESC LIMIT 99;']
        yield 'boundary-'+str(k),schema(4096,k),choices
    yield 'other-source',schema(4096,23)+'CREATE TABLE u(id INTEGER PRIMARY KEY,x INTEGER,tag TEXT);INSERT INTO u VALUES(1,5,\'one\');',[a+b.replace('FROM t','FROM u'),a+'DROP TABLE u;'+b]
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
    print(f'{hits}/{total} exact ordered batches with reopen')
    return int(hits!=total)
if __name__=='__main__':raise SystemExit(main())
