"""Open compatibility probes, including unsupported features. Never exclude failures from reports."""
from pathlib import Path
import compare,matrix,json,sys,tempfile
def batches():
    yield 'vacuum',["create table a(a);insert into a values(1),(2);delete from a where a=1;vacuum;select * from a;"]
    yield 'analyze',["create table a(k,v);create index ix on a(k);insert into a values(1,'x'),(2,'z');analyze;select * from sqlite_stat1;"]
    yield 'explain',["create table t(a,b);explain query plan select * from t where a=1;"]
    yield 'page-size',["pragma page_size=1024;create table a(x);insert into a values('data');pragma page_size;"]
    yield 'utf16',["pragma encoding='UTF-16le';create table t(x text);insert into t values('Grüße');pragma encoding;"]
    yield 'wal-mode',["pragma journal_mode=WAL;create table kv(k text primary key,v);insert into kv values('a',1);","pragma journal_mode;select * from kv;"]
    yield 'temp-tables',["create temp table x(v);insert into x values(1);select * from x;"]
    yield 'attached',["attach ':memory:' as other;create table other.test(a int);insert into other.test values(1);select * from other.test;detach other;"]
    yield 'virtual-json',["select key,value,type from json_each('[1,2,null]');"]
    yield 'series',["select value from generate_series(1,7,2);"]
    yield 'pragma-table',["create table x(id integer primary key,v text);select * from pragma_table_info('x');"]
    yield 'overflow-catalog',["".join(f"create table test_{j}(id integer primary key,value text);" for j in range(90)), "select count(*) from sqlite_schema;"]
    yield 'big-index',["create table x(k text unique);insert into x values"+','.join(f"('x{j:05d}')" for j in range(1200))+";","select count(*) from x;"]
    yield 'delete-limit',["create table x(v);insert into x values(1),(2),(3);delete from x limit 1;select * from x;"]
    yield 'returning-rollback',["create table t(k integer primary key,v);begin;insert into t values(1,2);insert or rollback into t values(1,4);","select * from t;"]
    yield 'trigger-visibility',["create table t(a);create table log(n);create trigger audit after insert on t begin insert into log select count(*) from t;end;insert into t values(1),(2),(3);select * from log;"]
    yield 'update-from',["create table x(a,b);create table y(a,b);insert into x values(1,2);insert into y values(1,5);update x set b=y.b from y where x.a=y.a;select * from x;"]
    yield 'strict-coercion',["create table s(k int,v any) strict;insert into s values('0001','0042');select typeof(k),typeof(v),k,v from s;"]
    yield 'distinct-cte',["with recursive x(n) as (values(1) union select n+1 from x where n<4) select n from x;"]
    yield 'custom-csv',[".mode csv\n.separator ,\nselect 1 as a,null as b;\n"]
    yield 'database-list',["pragma collation_list;pragma table_list;"]
    yield 'multiword-error',["select 1+2 as one, 3 as three, 'longlonglonglonglonglonglonglonglonglonglonglonglong', missing as z;"]
    yield 'comment',["select 42 -- comment\n;"]
    yield 'keyword-default',["create table t(n default true);insert into t default values;select * from t;"]
    yield 'blind-params',["select :abc,?,?10,@sal,$one;"]
    yield 'unusual-text',["select cast(x'FF80' as text);"]
    yield 'arith-overflow',["select -9223372036854775808,-9223372036854775808 / -1, 0xffffffffffffffff, (1<<62)+(1<<62);"]
    yield 'rename-dependent',["create table t(a,b);create view v as select a,b from t;alter table t rename column b to n;select * from sqlite_schema;"]
    yield 'column-mode',[".mode column\nselect 1 as a,'abc' as b;\n"]
    yield 'box-mode',[".mode box\nselect 1 as a,'abc' as b;\n"]
    yield 'strict-violation',["create table t(k int) strict;insert into t values('hi');"]
    yield 'view-writes',["create table a(v);create view t as select v from a;create trigger write_t instead of insert on t begin insert into a values(new.v);end;insert into t values(1);select * from a;"]
    yield 'pragma-index-list',["create table t(k text primary key,v int unique) without rowid;pragma index_list(t);pragma table_list;"]
    yield 'formatting-round',["select 1.0/3,printf('%g',0.1), 'ä' like 'Ä',length('🌒');"]
    yield 'like-escape',["select 'x_' like 'x!_' escape '!';"]
    yield 'limit-negative',["select 1 limit -1 offset -4;"]
    yield 'savepoint-shadow',["create table t(x);savepoint s;insert into t values(1);savepoint s;insert into t values(2);rollback to s;release s;release s;select * from t;"]
    yield 'null-display',[".nullvalue NULL\nselect null,1;\n"]
    yield 'union-views',["create table t(x);insert into t values(1),(2);create view v as select x from t;select * from v union select 3;"]
    yield 'hot-replace',["create table t(a integer primary key,b text unique);insert into t values(1,'a'),(2,'b');insert or replace into t values(2,'a');select * from t;"]
if __name__=='__main__':
    matrix.batches=batches
    directory=Path.cwd()
    sys.argv[1:3]=[str(Path(x).resolve()) for x in sys.argv[1:3]]
    import os
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        try:
            result=matrix.main()
            (directory/"frontier.json").write_bytes(Path("matrix.json").read_bytes())
        finally:
            os.chdir(directory)
    sys.exit(result)
