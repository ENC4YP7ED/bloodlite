"""Additional open parity probes. Report every mismatch, including unsupported operations."""
import matrix,sys,os,tempfile,json
from pathlib import Path
def batches():
    yield 'compound-dml',["create table a(k integer primary key,v);insert into a values(1,'one'),(2,'two');update a set (k,v)=(k+10,upper(v)) where k>0 returning *;","select * from a;"]
    yield 'rename-constraint',["create table t(x text unique);insert into t values('a');alter table t rename to items;","select * from sqlite_master;"]
    yield 'without-pk-pragma',["create table w(k text primary key,n int unique) without rowid;pragma index_list(w);pragma index_xinfo(w);"]
    yield 'multi-conflict',["create table t(a unique,b unique);insert into t values(1,2);insert into t values(3,2) on conflict(a) do nothing on conflict(b) do update set a=excluded.a;select * from t;"]
    yield 'update-or-fail',["create table t(k integer primary key,item integer unique);insert into t values(1,1),(2,2),(3,3);","update or fail t set item=9;","select * from t;"]
    yield 'insert-or-fail',["create table x(a unique);insert or fail into x values(1),(1),(2);","select * from x;"]
    yield 'upsert-invalid',["create table t(a,b);insert into t values(1,2) on conflict(a) do nothing;"]
    yield 'nested-trigger',["create table t(x);create trigger bump after insert on t begin update t set x=x+1 where rowid=new.rowid;end;insert into t values(1),(2);select * from t;"]
    yield 'wal-transaction',["pragma journal_mode=wal;create table t(x);begin;insert into t values(6);insert into t values(7);commit;pragma wal_checkpoint;","select * from t;pragma journal_mode=delete;"]
    yield 'wal-update',["pragma journal_mode=wal;create table t(x);insert into t values(1);","update t set x=2;","pragma journal_mode;select * from t;"]
    yield 'empty-table-transaction',["begin;create table test(a);rollback;","select * from sqlite_schema;"]
    yield 'negative-pragma',["pragma user_version=-7;pragma application_id=2147483647;","pragma user_version;pragma application_id;"]
    yield 'strict-generated',["create table t(v int, n text as (v*3) stored) strict;insert into t values(2);select n,typeof(n) from t;"]
    yield 'pragma-foreign-keys',["pragma foreign_keys=on;pragma foreign_keys;begin;pragma foreign_keys=off;pragma foreign_keys;rollback;pragma foreign_keys;"]
    yield 'check-conflict',["create table t(x int, constraint positive check(x>0));insert or ignore into t values(0),(-1),(2);select rowid,x from t;"]
    yield 'compound-rollback',["create table t(a text unique);begin;insert into t values('yes');insert or rollback into t values('yes');","select count(*) from t;"]
    yield 'set-default',["pragma foreign_keys=on;create table p(k integer primary key);create table c(k int default 0 references p on delete set default);insert into p values(0),(1);insert into c values(1);delete from p where k=1;select * from c;"]
    yield 'recursive-order',["with recursive t(a) as (values(1) union all select a+1 from t where a<5) select * from t order by a desc limit 3;"]
    yield 'recursive-cycle',["with recursive t(a) as (values(1) union select (a+1)%5 from t) select * from t;"]
    yield 'schema-generations',["create table x(a);alter table x add column b text default 'b';alter table x add column c int default 1;insert into x values(1,'a',5);","select * from x;"]
    yield 'sqlite-parameters',["select ?,?2,:hello,@world,$one;"]
    yield 'explain-bytecode',["explain select 1+2;"]
    yield 'pattern-regexp',["select 'hello' regexp 'h.*o';"]
    yield 'memory-attach-join',["create table a(k int);insert into a values(1);attach ':memory:' as b;create table b.foo(k int);insert into b.foo values(1);select * from a join b.foo using(k);"]
    yield 'drop-view',["create table a(v);create view sample as select v from a;drop view sample;select * from sqlite_schema;"]
    yield 'vacuum-copy-layout',["create table t(k integer primary key,v text unique);insert into t values(1,'a'),(3,'c'),(2,'b');delete from t where k=3;vacuum;","select * from t;pragma integrity_check;"]
    yield 'pragma-security',["pragma query_only=ON;create table t(x);","select * from sqlite_schema;"]
    yield 'ddl-default',["create table t(a default (1+1), b text default 'x');insert into t default values;select * from t;"]
    yield 'subqueries-cte',["with q(a) as (select 1 union all select 2) select (select max(a) from q),q.a from q;"]
    yield 'rtree',["create virtual table t using rtree(id,minX,maxX);"]
    yield 'fts5',["create virtual table docs using fts5(body);"]
    yield 'database-encoding',["pragma encoding='UTF-16be';create table t(k integer primary key,v text unique);insert into t values(3,'🌙'),(1,'Über');","pragma encoding;select hex(v),length(v) from t order by k;"]
    yield 'high-rowid',["create table t(k integer primary key);insert into t values(-9223372036854775808),(9223372036854775807);","select * from t;"]
    yield 'nullable-pk',["create table t(a text primary key,b);insert into t values(null,1),(null,2);select rowid,* from t;"]
    yield 'quoted-name',["create table [a b]([col 1] int, [other name] text default 'x');insert into [a b] ([col 1]) values(5);", "select * from [a b];"]
if __name__=='__main__':
    matrix.batches=batches
    directory=Path.cwd()
    sys.argv[1:3]=[str(Path(x).resolve()) for x in sys.argv[1:3]]
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        try:
            rc=matrix.main()
            (directory/"additional.json").write_bytes(Path("matrix.json").read_bytes())
        finally:
            os.chdir(directory)
    sys.exit(rc)
