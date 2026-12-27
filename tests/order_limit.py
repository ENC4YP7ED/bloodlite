#!/usr/bin/env python3
"""Compare bounded ORDER BY against an external SQLite CLI on identical files."""
from pathlib import Path
import json, random, subprocess, sys, tempfile

DATA = """CREATE TABLE t(id INTEGER PRIMARY KEY,score INTEGER,label TEXT,tag);
INSERT INTO t VALUES (1,9,'red',1),(2,8,'Red',2.5),(3,7,'red ',NULL),(4,9,'RED',0),(5,5,'amber',x'ff'),(6,3,'青','blue'),
(7,NULL,'ä',-1),(8,NULL,'Ä','9'),(9,-1,NULL,''),(10,9,'red',1),(11,4,'red',1),(12,4,'Red',NULL),(13,20,'red  ',2);
"""
CHECK = 'PRAGMA integrity_check;SELECT id,quote(score),quote(label),quote(tag) FROM t ORDER BY id;'
BAD = 'abs(-9223372036854775808)'
def cases():
    tails = ['LIMIT 0','LIMIT 1','LIMIT 2','LIMIT 3 OFFSET 1','LIMIT 3, 5','LIMIT 8 OFFSET 4',
             'LIMIT 8 OFFSET 9','LIMIT 13','LIMIT 8 OFFSET 200','LIMIT 9223372036854775807 OFFSET 9223372036854775807',
             'LIMIT -1 OFFSET 2','LIMIT 1+1 OFFSET -3']
    for projection,filters,keys in [
        ('id,score','','score DESC'),('id,score','','score,id DESC'),
        ('id,score,label','','score DESC NULLS FIRST, label COLLATE NOCASE'),
        ('*,rowid','','score NULLS LAST,id DESC'),('id AS k, score AS rank','','rank DESC,k'),
        ('id,score','WHERE score>3','2 DESC,1'),('id,score','WHERE id%3!=2','score DESC,id'),
        ('id,tag,label','','tag ASC NULLS LAST,label DESC'),('id,label','','label COLLATE RTRIM, id DESC'),
        ('id,label','','label COLLATE NOCASE DESC NULLS LAST'),('id,score','','score%4 DESC,id'),
        ('id,abs(score-2) AS x','','x DESC,id DESC'),('id,score','','-score + 1, substr(label,1,1)'),
        ('id,label','WHERE score IS NOT NULL','id DESC'),('id,score','','rowid'),
        ('DISTINCT score','','score ASC NULLS LAST'),('DISTINCT score','','score DESC'),
        ('DISTINCT label COLLATE NOCASE AS n','','n'),('DISTINCT score, label','','score DESC,2'),
        ('DISTINCT tag','','tag DESC'),('DISTINCT score','','label,score'),
        ('id,score','WHERE 0','label'),('id,score','WHERE id IN (2,1,3,7,5)','score DESC,id'),
        ('id,label','WHERE score<9 OR tag IS NULL','length(label), label COLLATE RTRIM DESC')]:
        for tail in tails:
            yield 'order',f"SELECT {projection} FROM t {filters} ORDER BY {keys} {tail};"
    for op in ('<','<=','=','==','!=','<>','>','>='):
        for rhs in ('9','3.5',"'9'",'NULL'):
            yield 'filters',f"SELECT id,label FROM t WHERE score {op} {rhs} ORDER BY score DESC, label, id LIMIT 2 OFFSET 1;"
    for row in (1,3,4,7,10,12):
        term=f'CASE id WHEN {row} THEN {BAD} ELSE id END'
        for tail in ('LIMIT 1','LIMIT 2','LIMIT 1 OFFSET 3','LIMIT 1 OFFSET 9'):
            for q in (f'SELECT {term} FROM t ORDER BY score',
                      f'SELECT id FROM t ORDER BY score,{term}',
                      f'SELECT DISTINCT {term} FROM t ORDER BY score',
                      f'SELECT id FROM t WHERE {term}>0 ORDER BY score'):
                yield 'errors',q+' '+tail+';'
    for q in [
        'SELECT id,score FROM t ORDER BY missing LIMIT 1;',
        'SELECT id,score FROM t ORDER BY score LIMIT NULL;',
        "SELECT id,score FROM t ORDER BY score LIMIT 'x';",
        "SELECT id,score FROM t ORDER BY score LIMIT '02' OFFSET 0.0;",
        "SELECT id,score FROM t ORDER BY score LIMIT 1 OFFSET 'bogus';",
        'SELECT id,score FROM t ORDER BY score COLLATE unknown LIMIT 1;',
        'SELECT id,score FROM t ORDER BY score LIMIT -1;',
        'SELECT id,score FROM t ORDER BY score LIMIT ?;',
        'SELECT id,score FROM t ORDER BY 3 LIMIT 1;',
        'SELECT DISTINCT score, count(*) FROM t GROUP BY score ORDER BY 2 DESC,1 LIMIT 3;',
        'SELECT x.id, x.score FROM main.t AS x ORDER BY x.score DESC,x.id LIMIT 7;',
        'SELECT id,row_number() OVER(ORDER BY score) AS n FROM t ORDER BY score DESC LIMIT 3;',
        'SELECT * FROM (SELECT * FROM t ORDER BY score DESC LIMIT 6) ORDER BY tag LIMIT 3;',
        'WITH x AS (SELECT * FROM t WHERE id<10) SELECT id FROM x ORDER BY score DESC LIMIT 5;',
        'SELECT a.id,b.id FROM t a JOIN t b ON a.label=b.label ORDER BY a.score,b.score,a.id,b.id LIMIT 4;',
        'SELECT id,(SELECT max(score) FROM t) FROM t ORDER BY score LIMIT 4;',
        'SELECT (SELECT id FROM t ORDER BY score LIMIT 3 OFFSET 2);',
        'SELECT score FROM t UNION ALL SELECT id FROM t ORDER BY 1 LIMIT 3;',
        'PRAGMA reverse_unordered_selects=1; SELECT id FROM t ORDER BY score LIMIT 5;',
        'SELECT id,score FROM t WHERE id=2 ORDER BY score LIMIT 1;',
        'CREATE INDEX ix ON t(score); SELECT id,score FROM t ORDER BY score DESC LIMIT 3;',
        'CREATE INDEX ix ON t(score,label); SELECT id FROM t ORDER BY score DESC,label ASC LIMIT 5;',
        'CREATE INDEX ix ON t(score); SELECT DISTINCT label FROM t ORDER BY score LIMIT 4;',
        'INSERT INTO t VALUES (-20, 9, NULL,NULL); SELECT id FROM t ORDER BY score DESC LIMIT 4;',
        'DELETE FROM t; SELECT id FROM t ORDER BY score LIMIT 1;',
        'DELETE FROM t WHERE id!=1; SELECT id FROM t ORDER BY score LIMIT 1;',
        'CREATE TABLE tmp AS SELECT id,score,label FROM t ORDER BY score DESC LIMIT 3; SELECT * FROM tmp;',
        'INSERT INTO t(score,label) SELECT score,label FROM t ORDER BY score DESC LIMIT 3; SELECT * FROM t;',
        "SELECT id FROM t WHERE NOT (id==3 OR score IS NULL) ORDER BY score LIMIT 5;",
        "SELECT id FROM t WHERE score IS DISTINCT FROM 9 ORDER BY score LIMIT 5;",
    ]:yield 'contexts',q
    rng=random.Random(40827)
    for _ in range(120):
        cols=rng.choice(['id,score,label','DISTINCT score','DISTINCT score,label','id,tag,label,score'])
        exprs=['score','label','abs(score)','label COLLATE NOCASE','label COLLATE RTRIM','tag','id']
        keys=','.join(x+rng.choice([' ASC',' DESC'])+rng.choice(['',' NULLS FIRST',' NULLS LAST']) for x in rng.sample(exprs,rng.randrange(1,5)))
        tail=f"LIMIT {rng.randrange(1,12)} OFFSET {rng.randrange(0,8)}"
        yield 'random',f"SELECT {cols} FROM t ORDER BY {keys} {tail};"
    for count in (25,53,1000,10000):
        vals=','.join(f"({rng.randrange(31)-15},'str{rng.randrange(38):02d}')" for _ in range(count))
        yield 'bulk',f"INSERT INTO t(score,label) VALUES {vals}; SELECT id,label,score FROM t ORDER BY score DESC,label,id LIMIT 61 OFFSET 8;"

def run(exe,path,sql):
    p=subprocess.run([exe,'case.db'],input=(sql+'\n').encode(),cwd=path,capture_output=True,timeout=12)
    return dict(status=p.returncode,out=p.stdout,err=p.stderr,files={f.name:f.read_bytes() for f in path.iterdir() if f.is_file()})
def main():
    a,b=[str(Path(x).resolve()) for x in sys.argv[1:3]]
    records=[]
    with tempfile.TemporaryDirectory() as tmp:
        seed=run(a,Path(tmp),DATA)
        assert not seed['status'] and not seed['err']
    for group,sql in cases():
        issues=[]
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            for d in (left,right):(Path(d)/'case.db').write_bytes(seed['files']['case.db'])
            for stage,script in enumerate([sql,CHECK]):
                x,y=run(a,Path(left),script),run(b,Path(right),script)
                for k in x:
                    if x[k]!=y[k]:
                        print(group,sql[:130],stage,k,repr(x[k])[:120],repr(y[k])[:120],flush=True)
                        issues.append(dict(stage=stage,key=k,expected=repr(x[k])[:512],actual=repr(y[k])[:512]))
        records.append(dict(group=group,sql=sql,issues=issues))
    hits=sum(not r['issues'] for r in records)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(records,indent=2)+'\n')
    print(f'{hits}/{len(records)} exact ORDER BY LIMIT cases')
    return int(hits!=len(records))
if __name__=='__main__':raise SystemExit(main())
