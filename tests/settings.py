"""Differential checks for connection settings. Supply reference CLI and candidate CLI."""
import json,sys,subprocess,tempfile
from pathlib import Path
def cases():
    for k in ("automatic_index","short_column_names","full_column_names","recursive_triggers","ignore_check_constraints","count_changes","read_uncommitted","trusted_schema","foreign_keys","query_only","reverse_unordered_selects","defer_foreign_keys","legacy_alter_table","checkpoint_fullfsync","fullfsync","cell_size_check"):
        yield k,';'.join(f'PRAGMA {k}{v}' for v in ("","=1","","=OFF","","=yes","","=0",""))+';'
    for k,values in {
        "synchronous":["NORMAL","OFF","FULL","EXTRA","1"],
        "journal_size_limit":["-2","4088","0"],
        "cache_size":["-1024","2000","0"],
        "cache_spill":["OFF","ON","2500","0"],
        "temp_store":["FILE","MEMORY","DEFAULT","1","2"],
        "locking_mode":["EXCLUSIVE","NORMAL"],
        "secure_delete":["1","0","FAST"],
        "analysis_limit":["1000","0","-1"],
        "wal_autocheckpoint":["1000","0","17"],
        "max_page_count":["0","1024","4294967294"],
        "busy_timeout":["0","1000","-1"],
        "threads":["1","100","0"],
        }.items():
        yield k,f'pragma {k};'+''.join(f'pragma {k}={v};pragma {k};' for v in values)
    for k in ("pragma_list","module_list","auto_vacuum","cache_spill","data_version","database_list","default_cache_size","table_info(sqlite_master)","table_xinfo(sqlite_schema)"):
        yield k,f'pragma {k};'
    tests=[
    "pragma case_sensitive_like=on;select 'A' like 'a','abc' like 'a%', 'ABC' like 'a_c',like('Ab%','abc');pragma case_sensitive_like=off;select 'A' like 'a';",
    "pragma ignore_check_constraints=ON;create table a(a check(a>2));insert into a values(1);select * from a;",
    "pragma count_changes=on;create table a(a);insert into a values(1),(2);update a set a=a+1;delete from a; insert into a values(4) returning *;",
    "pragma foreign_keys=on;create table a(k primary key);create table b(k references a);begin;pragma defer_foreign_keys=on;insert into b values(1);insert into a values(1);commit;pragma defer_foreign_keys;select * from b;",
    "pragma foreign_keys=on;create table a(k primary key);create table b(k references a);begin;pragma defer_foreign_keys=on;insert into b values(1);commit;",
    "pragma recursive_triggers=on;create table t(a);create trigger r after insert on t when new.a<6 begin insert into t values(new.a+1);end;insert into t values(1);select * from t;select changes(),total_changes();",
    "begin;pragma synchronous=full;",
    "pragma reverse_unordered_selects=on;create table a(a);insert into a values(4),(5),(2);select * from a;select * from a order by a;select group_concat(a) from a;",
    "create table a(a);insert into a values(4),(5),(2);pragma short_column_names=off;pragma full_column_names=on;select a,a.a,a.a as hi from a;select * from a;",
    "create table t(x,y);pragma full_column_names=on;select t.*,x,y as u from t;",
    "attach ':memory:' as o;pragma database_list;create temp table t(x);pragma database_list;",
    "select * from pragma_pragma_list where name like '%key%';",
    "pragma max_page_count=1;create table t(x);",
    "create table t(x);pragma max_page_count=1;pragma max_page_count;",
    "create table t(x unique);insert into t values(42);reindex t;reindex;select * from t;",
    "reindex no_such;",
    "reindex binary;reindex nocase;reindex rtrim;",
    "create table t(x);create view v as select x,1 as y from t;pragma table_info(v);pragma table_xinfo(v);",
    ]
    for i,sql in enumerate(tests):yield 'behavior-'+str(i),sql
def invoke(exe,db,sql):
    r=subprocess.run([exe,'-quote','-header',db,sql],capture_output=True,timeout=10)
    return r.returncode,r.stdout,r.stderr
if __name__=="__main__":
    executables=[str(Path(s).resolve()) for s in sys.argv[1:3]]
    bad=[]
    rows=list(cases())
    for name,sql in rows:
        a,b=[invoke(e,':memory:',sql) for e in executables]
        if a!=b:bad.append(dict(name=name,sql=sql,expected=str(a)[:512],actual=str(b)[:512]))
    for i,case in enumerate(bad):print(case["name"],case["expected"][:185],case["actual"][:185])
    print(len(rows)-len(bad),'passed,',len(bad),'failed')
    Path("settings-results.json").write_text(json.dumps(dict(total=len(rows),failures=bad),indent=2))
    sys.exit(int(bool(bad)))
