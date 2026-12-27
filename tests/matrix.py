"""Run each SQL batch twice against isolated files, then reopen in each CLI.
Compare every byte, including diagnostics, file creation and all trailing bytes."""
import json, tempfile, subprocess, sys
from pathlib import Path
import compare
def batches():
    yield 'unique-nocase', ["create table t(x text collate nocase unique,y);insert into t values('bob',0),('Alice',2);insert or ignore into t values('Bob',3);select * from t;", "select * from t;pragma index_list(t);pragma index_info(sqlite_autoindex_t_1);"]
    yield 'compound-key',["create table a(a,b,c, primary key(a,b));insert into a values(1,'b',2),(1,'c',3);", "pragma table_info(a);select * from a;"]
    yield 'upsert',["create table a(k text unique,n int);insert into a values('foo',4);insert into a values('foo',3),('bar',6) on conflict(k) do update set n=n+excluded.n returning *;","select * from a;"]
    yield 'replace',["create table t(a integer primary key,b text unique);insert into t values(3,'a'),(4,'b');replace into t values(4,'a');select * from t;"]
    yield 'autoincrement',["create table a(k integer primary key autoincrement,n text unique);insert into a(n) values('abc'),('foo');delete from a where k=2;","insert into a(n) values ('def');select * from sqlite_sequence;select * from a;"]
    yield 'defaults',["create table a(k integer primary key,n text default 'abc',num int default (2+3));insert into a default values returning *;", "pragma table_info(a);select * from a;"]
    yield 'updates',["create table t(id integer primary key,v text);insert into t(v) values('one'),('two'),('three') returning id,v;update t set v=upper(v) where id>=2 returning rowid,v;delete from t where id=1 returning *;select total_changes(),changes(),last_insert_rowid();"]
    yield 'insert-select',["create table a(id integer primary key,n);insert into a values(3,10),(2,20);insert into a(n) select n*2 from a order by id; select * from a;"]
    yield 'rowid',["create table t(a);insert into t(rowid,a) values(-5,'a'),(0,'b'),(128,'c');update t set rowid=5 where a='a';select rowid,a from t;"]
    yield 'strict',["create table a(x int,y text) strict;insert into a values('2',3);select * from a;", "insert into a values('abc','xy');"]
    yield 'check',["create table a(x int check(x>0),y int);insert into a values(3,4);", "update a set x=-1;","select * from a;"]
    yield 'view',["create table a(x);insert into a values(1),(3);create view v(x2) as select x*2 from a;select * from v;","select * from v;"]
    yield 'trigger',["create table t(x);create table audit(v);create trigger log after insert on t when new.x>0 begin insert into audit values(new.x*2);end;insert into t values(0),(4),(5);select * from audit;","insert into t values(9);select * from audit;"]
    yield 'trigger-history',["create table t(k integer primary key,v);create table audit(k,before,after);create trigger history after update of v on t begin insert into audit values(old.k,old.v,new.v);end;insert into t values(1,'a');update t set v='b';select * from audit;"]
    yield 'foreign',["pragma foreign_keys=on;create table p(id integer primary key);create table c(id int references p on delete cascade on update cascade);insert into p values(1);insert into c values(1);update p set id=2;select * from c;delete from p;select count(*) from c;", "pragma foreign_key_list(c);pragma foreign_key_check;"]
    yield 'foreign-failed',["pragma foreign_keys=on;create table p(id integer primary key);create table c(id int references p);insert into c values(5);"]
    yield 'deferred',["pragma foreign_keys=on;create table p(id integer primary key);create table c(id int references p deferrable initially deferred);begin;insert into c values(1);insert into p values(1);commit;select * from c;"]
    yield 'savepoint',["create table t(v);savepoint a;insert into t values(1);savepoint b;insert into t values(2);rollback to b;release b;insert into t values(3);release a;select * from t;"]
    yield 'savepoint-repeat',["begin;create table t(v);savepoint a;insert into t values('bad');rollback to a;insert into t values('good');release a;commit;select * from t;"]
    yield 'pragmas',["pragma user_version=42;pragma application_id=1234;create table t(v);","pragma user_version;pragma application_id;pragma page_count;pragma freelist_count;pragma schema_version;"]
    yield 'cte',["with x(k,n) as (values(2,'b'),(1,'a')) select n,k from x order by k;"]
    yield 'recursive',["with recursive x(n) as (values(1) union all select n+1 from x where n<10) select sum(n) from x;"]
    yield 'index',["create table x(a,b text);insert into x values(1,'d'),(2,'a');create index y on x(b collate nocase desc,a);","pragma index_xinfo(y);select * from x order by b;"]
    yield 'drop',["create table a(x);create table b(y);insert into a values(1);drop table a;","create table c(z);select * from sqlite_master;"]
    yield 'alter-add',["create table a(x);insert into a values('data');alter table a add column y int default 7;select * from a;", "select * from a;"]
    yield 'alter-rename',["create table a(x);insert into a values('data');alter table a rename column x to y;alter table a rename to b;select * from b;"]
    yield 'ctas',["create table a as select 1 as id,'hello' as s union all select 2,'ok';select * from a;"]
    yield 'analytics',["create table x(k,n);insert into x values(1,2),(2,3),(1,4);select k,sum(n) as total from x group by k having sum(n)>2 order by total desc;"]
    yield 'analytic-window',["create table x(k,n);insert into x values(1,2),(2,3),(1,4);select k,n,row_number() over(partition by k order by n),sum(n) over(order by n) from x order by n;"]
    yield 'scalar',["select 1+2*3,cast('3' as integer),null is null,case when 1 between 0 and 1 then 42 end,'str' like 's%',hex('A');"]
    yield 'join',["create table x(k);create table y(k,n);insert into x values(1),(2);insert into y values(1,3);select x.k,y.n from x left join y using(k) order by x.k;"]
    yield 'subqueries',["create table x(k);insert into x values(1),(2);select k,(select count(*) from x as y where y.k<=x.k) from x order by k;"]
    yield 'dump',["create table t(x unique);create index ix on t(x);insert into t values('ok');create view v as select * from t;",".dump"]
    yield 'generated',["create table a(x int,y int as (x*2), z text generated always as (y||'!') stored);insert into a values(3),(5);select * from a;","update a set x=8 where y=6 returning *;pragma table_info(a);pragma table_xinfo(a);select * from a;"]
    yield 'generated-index',["create table a(x int,y int as (x*2) unique);insert into a(x) values(3),(5);insert or ignore into a values(3);","select * from a;pragma integrity_check;"]
    yield 'generated-write',["create table a(x int,y int as (x*2));insert into a values(3);", "update a set y=42;"]
    yield 'partial',["create table t(a,b);insert into t values(3,0),(2,1),(4,1);create index ix on t(a) where b=1;pragma index_list(t);","insert into t values(1,1),(6,2);select * from t order by a;"]
    yield 'expression-index',["create table t(a);insert into t values('bc'),('CD'),('abc');create index iy on t(lower(a));pragma index_info(iy);","select * from t order by lower(a);"]
    yield 'partial-unique',["create table t(a,b);create unique index live on t(lower(a)) where b=1;insert into t values('alpha',1),('ALPHA',0);","insert into t values('ALPHA',1);"]
    yield 'drop-column',["create table t(x,y text, z real);insert into t values(1,'ok',4.5);alter table t drop column y;select * from t;","pragma table_info(t);select sql from sqlite_master;"]
    yield 'rename-index',["create table t(a,b);create index ix on t(b);alter table t rename column b to val;alter table t rename to demo;select * from sqlite_master;", "insert into demo values(3,'a');select * from demo;"]
    yield 'strict-nulls',["create table t(a int primary key,b real) strict;insert into t values(1,2),(2,3.5);","select typeof(b),b from t order by a;"]
    yield 'ordered-group',["create table t(k,v);insert into t values(1,4),(1,3),(2,7);select k,group_concat(v order by v),sum(v) filter(where v>3) from t group by k;"]
    yield 'json',["select json_object('a',json_array(1,null,'x')),json_extract('{\"a\":[1,2]}','$.a[1]');"]
    yield 'without',["create table pairs(a text,b int,c,primary key(a,b desc)) without rowid;insert into pairs values ('d',2,1),('z',1,3),('a',4,4);select * from pairs;", "pragma table_info(pairs);pragma index_list(pairs);select * from pairs;"]
    yield 'without-extra',["create table w(k integer primary key,v text unique) without rowid;insert into w values(4,'a'),(1,'b');select * from w;","select * from w;pragma index_xinfo(sqlite_autoindex_w_1);pragma index_xinfo(sqlite_autoindex_w_2);"]
    yield 'without-conflict',["create table w(k text primary key,v) without rowid;insert into w values('x',1);","insert into w values('x',2);"]
    yield 'savepoint-fk',["pragma foreign_keys=on;create table p(k integer primary key);create table c(k references p deferrable initially deferred);savepoint tx;insert into c values(1);release tx;"]
    yield 'deferred-failed',["pragma foreign_keys=on;create table p(k integer primary key);create table c(k references p deferrable initially deferred);begin;insert into c values(1);commit;"]
    yield 'cascade-multiple',["pragma foreign_keys=on;create table p(a,b,unique(a,b));create table c(x,y,foreign key(x,y) references p(a,b) on delete set null);insert into p values(1,2);insert into c values(1,2);delete from p;select * from c;"]
    yield 'view-chain',["create table t(a,b);insert into t values(2,3);create view v as select a,b,a+b as s from t;create view vv as select s from v;","select * from vv;"]
    yield 'dates',["select date('2000-02-29','+1 year'),datetime(0,'unixepoch'),strftime('%Y-%m-%d','2024-06-07'), julianday('2000-01-01');"]
    yield 'formatting',["select format('%06d:%s',123,'ok'),printf('%.2f',1.25),cast(123.456 as text);"]
    yield 'shell-auto',["create table t(k integer primary key autoincrement,v);insert into t(v) values('abc');",".dump"]
    yield 'shell-view',["create table t(k,v);create view v as select * from t;",".schema"]
    yield 'recursive-write',["create table t(n);with recursive cnt(x) as (values(1) union all select x+1 from cnt where x<100) insert into t select x from cnt;select sum(n) from t;"]
    yield 'update-subquery',["create table t(n);insert into t values(1),(2),(3);update t set n=(select sum(n) from t) where n=3; select * from t;"]
    yield 'long-error',["select 1,2,3,4,5,6,7,8,9,10,missing;"]
def main():
    programs=[str(Path(p).resolve()) for p in sys.argv[1:3]]
    data={}
    for name,batch in batches():
        with tempfile.TemporaryDirectory() as work:
            roots=[Path(work)/role for role in ['ref','sub']]
            for root in roots: root.mkdir()
            rows=[]
            for sql in batch:
                pair=[]
                for root,prog in zip(roots,programs):
                    try:
                        p=subprocess.run([prog,'sample.db',sql],cwd=root,capture_output=True,timeout=5)
                        code,out,err=p.returncode,p.stdout,p.stderr
                    except subprocess.TimeoutExpired as exc:
                        code,out,err=-1,exc.stdout or b'',exc.stderr or b''
                    f=root/'sample.db'
                    pair.append(dict(exit=code,stdout=out,stderr=err,db=f.read_bytes() if f.exists() else None))
                info=compare.compare(pair[0],pair[1],type('Step',(),dict(stdin=False,expected_exit=pair[0]['exit'])))
                info['sql']=sql
                if info['different']:
                    print(name,info['different'],info['db'].get('first_diff',''),*[str((e['stdout'][:95],e['stderr'][:130])) for e in pair])
                rows.append(info)
            data[name]=rows
    passed=sum(not any(i['different'] for i in rows) for rows in data.values())
    print(passed,'of',len(data),'match at every step')
    Path('matrix.json').write_text(json.dumps(data,indent=2))
    return int(passed<len(data))
if __name__=='__main__':sys.exit(main())
