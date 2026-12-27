"""Compare argument vectors including startup commands. No shell is used."""
import json, tempfile, subprocess, sys
from pathlib import Path
bins=[Path(x).resolve() for x in sys.argv[1:3]]
def cases():
    for fmt in ['list','json','csv','column','box','line','quote','markdown','table','html','tabs','ascii']:
        yield ['-cmd','.headers on',':memory:','.mode '+fmt,'select 2 as n,3 as b','select 5 as n,6 as b']
        yield ['-cmd','.mode '+fmt,':memory:','select 2 as a','select null as b']
    yield [':memory:', 'begin', 'create table t(a)', 'rollback', 'select * from sqlite_master']
    yield [':memory:', 'create table t(a primary key)', 'insert into t values(3)', 'select * from t', 'select changes()']
    yield [':memory:', 'select 1', 'select * from bad', 'select 3']
    yield [':memory:', 'select 1', 'select 2', 'select 3', 'select 4', 'select * from bad']
    yield ['-cmd','select 1','-cmd','select * from bad',':memory:', 'select 2']
    yield ['-cmd', 'select 1', '-cmd','begin',':memory:', 'select 22','commit']
    yield ['-cmd','begin',':memory:','create table t(x)','insert into t values(1)','commit','select * from t']
    yield ['-cmd', 'select 4', ':memory:']
    yield ['-cmd', 'create table q(x)', '-cmd', 'insert into q values (7)', ':memory:', '.schema','select * from q']
    yield ['-bail','-cmd','select * from bad',':memory:','select 2']
    yield ['-cmd','.mode csv','-cmd','.headers on',':memory:',"select 'abc,def' as t"]
    yield [':memory:','select 1', '.quit', 'select 2']
    yield [':memory:','select 3;select 4;', 'select 3', '.mode quote','select 4']
    yield [':memory:','create table t(a)','begin','insert into t values(1)','savepoint s','insert into t values(2)','rollback to s','commit','select * from t']
    yield [':memory:', '.mode insert mytab', "select 3 as id,'xo' as item"]
    yield [':memory:', '.nullvalue nada', 'select null']
    yield ['-cmd','.separator @',':memory:', 'select 1,2']
    yield ['-cmd','.mode json',':memory:', 'select 9', '.mode csv', 'select 1,2']
    yield ['-cmd','select 20',':memory:', 'select * from bad']
    yield ['-cmd','select 2','-cmd','select 3',':memory:','select 4','select 5']
    yield ['-cmd', '.mode invalid', ':memory:', 'select 1']
    yield ['-cmd','.parameter set :key 3',':memory:', 'select :key']
    yield [':memory:', '.parameter set :key 3', 'select :key']
    yield [':memory:', '.mode invalid', 'select 1']
    setup="create table a(a unique,b text);create table zz(c);create table abc(t primary key);create index ix on a(b);create index iy on zz(c);create view v as select a from a; insert into a values (1, char(10)||char(13));insert into zz values(42);"
    for cmd in ['.tables','.tables a%', '.tables a','.indexes','.indexes a','.indexes i%', '.indexes %', '.schema a%', '.schema ix', '.schema --nosys', '.dump a%', '.dump --data-only a', '.dump --preserve-rowids', '.dump', '.databases','.mode','.print a b','.dump a','.dump i%', '.dump a*', '.dump a zz', '.dump --data-only','.tables A*','.tables a%', '.schema a*','.schema a']:
        yield [':memory:',setup,cmd]
    for m in [2,3,7,9,10,11,12,13,14,15,16,17,18,19,20,21,24,29,51,60]:
        yield [':memory:',''.join('create table t%02d(x);'%i for i in range(m)),'.tables']
    yield [':memory:',setup,'.changes on','insert into a values(2,3);select * from zz;','delete from a']
    for mode in ['csv','json','box','tabs','insert foo']:
        yield [':memory:','.mode '+mode,'.mode']
    for sql in [['create table t(a)','pragma database_list','insert into t values(1)','select * from t'],['begin','create table t(a)','rollback'],['create table t(a unique)','insert into t values(3),(2),(1)','reindex t','select * from t'],['.mode json','select 2'],['create table t(a)','select * from bad','insert into t values(1)']]:
        yield ['@file',*sql]
def execute(exe,args,w):
    path=Path(w)/'test.db'
    a=[str(path) if s=='@file' else s for s in args]
    p=subprocess.run([exe,*a],input=b'select 7;\n',capture_output=True,timeout=10)
    return p.returncode,p.stdout,p.stderr,path.read_bytes() if path.exists() else None
bad=[]
rows=list(cases())
for i,args in enumerate(rows):
    with tempfile.TemporaryDirectory() as w:
        x=execute(bins[0],args,w)
        (Path(w)/'test.db').unlink(missing_ok=True)
        y=execute(bins[1],args,w)
    if x!=y:
        bad.append(dict(case=i,args=args,expected=str(x[:3])[:190],actual=str(y[:3])[:190],image=x[3]==y[3]))
        print(i, str(args)[:90],str(x[:3])[:140],str(y[:3])[:140],x[3]==y[3])
Path('batch-results.json').write_text(json.dumps(dict(total=len(rows),failures=bad),indent=2))
print(len(rows)-len(bad),'passed,',len(bad),'failed')
sys.exit(int(bool(bad)))
