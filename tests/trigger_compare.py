#!/usr/bin/env python3
"""Compare trigger execution, collation resolution and stored index order."""
from collections import Counter
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    report='SELECT count(*),min(x),max(x),changes(),total_changes(),last_insert_rowid() FROM a;'
    readback='SELECT count(*),min(x),max(x) FROM a;'
    pre='PRAGMA recursive_triggers=ON;CREATE TABLE a(x INT);'
    yield 'recursive-trigger',[pre+'CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<30 BEGIN INSERT INTO a VALUES(new.x+1);END;INSERT INTO a VALUES(1);','SELECT count(*) FROM a;']
    for n in [1,2,19,20,21,22,30,50,100,256,999,1000,1001,1002]:
        body=f'CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO a VALUES(new.x+1);END;'
        yield 'recursion',[pre+body+'INSERT INTO a VALUES(1);\n'+report,readback]
        yield 'update',[pre+'INSERT INTO a VALUES(1);'+f'CREATE TRIGGER u AFTER UPDATE OF x ON a WHEN new.x<{n} BEGIN UPDATE a SET x=x+1;END;UPDATE a SET x=1;\n'+report,readback]
    for n in [1,2,10,35,100]:
        for phase in ['AFTER','BEFORE']:
            for rec in ['OFF','ON']:
                sql=f'PRAGMA recursive_triggers={rec};CREATE TABLE a(x INT);CREATE TABLE log(info);'
                sql+=f'CREATE TRIGGER t {phase} INSERT ON a WHEN new.x<{n} BEGIN '
                sql+="INSERT INTO log VALUES('in:'||new.x||':'||new.rowid);"
                sql+="INSERT INTO a VALUES(new.x+1);"
                sql+="INSERT INTO log VALUES('out:'||new.x||':'||changes()||':'||last_insert_rowid());END;"
                sql+="INSERT INTO a VALUES(1);\n"+report
                yield 'order',[sql,'SELECT rowid,x FROM a; SELECT info FROM log;']
        sql=pre+f'CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO a VALUES(new.x+1);END;'
        yield 'multiple',[sql+'INSERT INTO a VALUES(1),(200);\n'+report,'SELECT rowid,x FROM a;']
        sql=pre+f'CREATE TRIGGER up AFTER DELETE ON a WHEN old.x<{n} BEGIN DELETE FROM a WHERE x=old.x+1;END;'
        yield 'delete',[sql+'INSERT INTO a VALUES'+','.join(f'({i})' for i in range(1,n+1))+';DELETE FROM a WHERE x=1;\n'+report,readback]
    for n in [2,35,65]:
        for failure in ["IGNORE","ABORT,'stop'","FAIL,'stop'","ROLLBACK,'stop'"]:
            sql=pre+f'CREATE TRIGGER t AFTER INSERT ON a BEGIN SELECT RAISE({failure}) WHERE new.x={n};INSERT INTO a VALUES(new.x+1);END;'
            yield 'raise',[sql+'INSERT INTO a VALUES(1);\n'+report,readback]
        sql=pre+"CREATE TABLE b(y);"+f'CREATE TRIGGER ta AFTER INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO b VALUES(new.x+1);END;CREATE TRIGGER tb AFTER INSERT ON b WHEN new.y<{n} BEGIN INSERT INTO a VALUES(new.y+1);END;'
        yield 'mutual',[sql+'INSERT INTO a VALUES(1);\n'+report,'SELECT * FROM a; SELECT * FROM b;']
    for n in [2,12,30,82]:
        for phase in ['AFTER','BEFORE']:
            for schema in ['x INT', 'id INTEGER PRIMARY KEY,x INT']:
                trial=f'PRAGMA foreign_keys=ON;PRAGMA recursive_triggers=ON;CREATE TABLE a({schema});'
                trial+=f'CREATE TRIGGER up {phase} INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO a(x) VALUES(new.x+1);END;'
                yield 'returning',[trial+'INSERT INTO a(x) VALUES(1),(200) RETURNING rowid,x;\n'+report,'SELECT rowid,x FROM a;']
        trial=pre+f'CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO a VALUES(new.x+1);END;'
        yield 'transaction',[trial+'BEGIN;INSERT INTO a VALUES(1);ROLLBACK;\n'+report,readback]
        trial=pre+f'CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<{n} BEGIN INSERT INTO a VALUES(new.x+1);END;'
        yield 'disabled',[trial+'PRAGMA recursive_triggers=OFF;INSERT INTO a VALUES(1);\n'+report,readback]
    for n in [999,1000,1001]:
        trial=pre+f'CREATE TRIGGER up AFTER INSERT ON a BEGIN INSERT INTO a SELECT new.x+1 WHERE new.x<{n};END;'
        yield 'select',[trial+'INSERT INTO a VALUES(1);\n'+report,readback]
    setup="CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);"
    yield 'custom-collation',[setup,'SELECT * FROM t ORDER BY label COLLATE unsupported;']
    for name in ['bad','MiXeD','"no such"','"💔"']:
        key='label COLLATE '+name
        for field in [key,'1 COLLATE '+name,'lower(label) COLLATE '+name,'(label COLLATE '+name+')']:
            for tail in ['',' DESC',' ASC NULLS LAST',' COLLATE binary']:
                yield 'missing',[setup, f'SELECT label FROM t ORDER BY {field}{tail};']
        for template in ['SELECT @ FROM t','SELECT @ FROM t ORDER BY 1','SELECT DISTINCT @ FROM t','SELECT @ FROM t UNION SELECT label FROM t',
                         'SELECT @ FROM t UNION ALL SELECT label FROM t','SELECT label FROM t GROUP BY @','SELECT MIN(@) FROM t','SELECT MAX(@) FROM t',
                         'SELECT SUM(@) FROM t','SELECT COUNT(DISTINCT @) FROM t','SELECT min(@,2) FROM t','SELECT coalesce(@,2) FROM t','SELECT nullif(@,2) FROM t',
                         'SELECT row_number() OVER (PARTITION BY @) FROM t','SELECT row_number() OVER (ORDER BY @) FROM t',
                         'SELECT group_concat(k ORDER BY @) FROM t','SELECT label FROM t WHERE @ LIKE \'f%\'','SELECT label FROM t WHERE @ IS NULL',
                         'SELECT label FROM t WHERE @=label','SELECT label FROM t WHERE label=@','CREATE INDEX tix ON t(@)','CREATE TABLE u(@)']:
            yield 'resolution',[setup,template.replace('@',key)+';']
    values=['0','000','0x','x','00x','x010','x10','000y','05','512','2','20','010.3','12.00','12.0','12','0012','0.12e2','-0','-10','-2','-1.1','-1.10','','1e0','abc','123456789012345678901234567890','a','A','a ','1.00001','-1.00001','1e-20','1e20']
    for name in ['decimal','uint','DeCiMaL','UiNt','NOCASE','RTRIM','BINARY']:
        prefix="CREATE TABLE d(x text);INSERT INTO d VALUES"+','.join(f"('{x}')" for x in values)+';'
        x='x COLLATE '+name
        for query in ['SELECT x FROM d ORDER BY @','SELECT x FROM d ORDER BY @ DESC','SELECT count(distinct @) FROM d',
                      'SELECT @,count(*) FROM d GROUP BY @','SELECT min(@),max(@) FROM d','SELECT DISTINCT @ FROM d',
                      "SELECT @='1',@<'1',@>'10',@='0' FROM d","SELECT group_concat(x,'|' ORDER BY @) FROM d",
                      'SELECT x,dense_rank() OVER (ORDER BY @) FROM d','SELECT x,row_number() OVER (PARTITION BY @ ORDER BY x) FROM d ORDER BY 1']:
            yield 'registered',[prefix,query.replace('@',x)+';']
        yield 'index',[prefix+f'CREATE INDEX di ON d({x});',f'SELECT x FROM d ORDER BY {x};']
        yield 'index',[f'CREATE TABLE u(x text COLLATE {name} UNIQUE);'+ "INSERT OR IGNORE INTO u VALUES('1'),('01'),('1.0'),('a1'),('a01');",'SELECT x FROM u ORDER BY x;']
        

def run(exe,root,sql):
    p=subprocess.run([exe,'data.db'],cwd=root,input=(sql+'\n').encode(),capture_output=True,timeout=25)
    return (p.returncode,p.stdout,p.stderr,{f.name:f.read_bytes() for f in root.iterdir() if f.is_file()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=5)
    args=parser.parse_args()
    programs=[x.resolve() for x in [args.sqlite3,args.bloodlite]]
    total=Counter()
    fail=Counter()
    for name,steps in cases():
        if args.group and name not in args.group.split(','):
            continue
        total[name]+=1
        with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
            for n,sql in enumerate(steps):
                a,b=[run(exe,Path(root),sql) for exe,root in zip(programs,[left,right])]
                if a!=b or a[0]<0 or b[0]<0:
                    fail[name]+=1
                    if fail[name]<=args.examples:
                        print('FAIL',name,total[name],n,steps[-1][:90],repr(a[:3])[:120],repr(b[:3])[:120], 'files' if a[3]!=b[3] else '',flush=True)
                    break
    for name,n in total.items():
        print(f'{name} {n-fail[name]}/{n}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
