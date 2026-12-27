"""Read-only pragma interfaces, virtual metadata, errors and fresh connections."""
import compare
import reopen_check

def cases():
    seed="CREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT UNIQUE); CREATE TABLE u(k REFERENCES t(id)); CREATE INDEX ux ON u(k);"
    profile=['analysis_limit','application_id','auto_vacuum','automatic_index','busy_timeout','cache_size',
             'cache_spill','case_sensitive_like','cell_size_check','checkpoint_fullfsync','collation_list',
             'compile_options','count_changes','data_version','database_list','default_cache_size',
             'defer_foreign_keys','empty_result_callbacks','encoding','foreign_key_check','foreign_key_list',
             'foreign_keys','freelist_count','full_column_names','fullfsync','function_list','hard_heap_limit',
             'ignore_check_constraints','incremental_vacuum','index_info','index_list','index_xinfo',
             'integrity_check','journal_mode','journal_size_limit','legacy_alter_table','locking_mode',
             'max_page_count','mmap_size','module_list','optimize','page_count','page_size','pragma_list',
             'query_only','quick_check','read_uncommitted','recursive_triggers','reverse_unordered_selects',
             'schema_version','secure_delete','short_column_names','shrink_memory','soft_heap_limit',
             'synchronous','table_info','table_list','table_xinfo','temp_store','temp_store_directory',
             'threads','trusted_schema','user_version','wal_autocheckpoint','wal_checkpoint','writable_schema']
    for name in ['pragma_'+n for n in profile]+['generate_series','fsdir','completion','json_each','json_tree','jsonb_each','jsonb_tree','pragma_unknown_item']:
        yield 'describe-'+name,[compare.Step(seed),compare.Step("PRAGMA table_xinfo("+name+"); PRAGMA table_info("+name+");",('-quote','-header')),compare.Step("SELECT * FROM pragma_table_xinfo('"+name+"'); PRAGMA integrity_check;",('-csv',))]
    for n in profile:
        if n not in ['function_list','database_list']:
            yield 'read-'+n,[compare.Step(seed),compare.Step("SELECT * FROM pragma_"+n+";",('-quote','-header')),compare.Step("PRAGMA module_list; PRAGMA integrity_check;")]
        yield 'arity-'+n,[compare.Step(seed),compare.Step("SELECT * FROM pragma_"+n+"('main','main','main');",stdin=True),compare.Step("PRAGMA module_list; SELECT count(*) FROM t;")]
    for n in ['auto_vacuum','cache_size','cache_spill','default_cache_size','journal_mode','journal_size_limit','locking_mode','max_page_count','page_count','page_size','synchronous']:
        for scope in ["'main'","'temp'","'absent'","NULL"]:
            yield f'{n}-{scope}',[compare.Step(seed),compare.Step('SELECT * FROM pragma_'+n+'('+scope+');',stdin=True),compare.Step("PRAGMA integrity_check;")]
    for n,arg in [('table_info','t'),('table_xinfo','t'),('index_info','ux'),('index_list','u'),('index_xinfo','ux'),('foreign_key_list','u'),('foreign_key_check','u')]:
        for scope in ["'main'","'absent'","NULL"]:
            yield f'{n}-{scope}',[compare.Step(seed),compare.Step("SELECT * FROM pragma_"+n+"('"+arg+"',"+scope+");",stdin=True),compare.Step("SELECT count(*) FROM pragma_table_list WHERE schema='main';")]
    tests=[
        "select schema, name from pragma_table_list where schema='main' order by name;",
        "select schema, name from pragma_table_list('t');",
        "select * from pragma_table_list('t','main');",
        "select arg,schema,* from pragma_table_info('t','MAIN');",
        "select arg,schema,* from pragma_index_xinfo('ux',NULL);",
        "select * from pragma_module_list;",
        "select * from PRAGMA_MODULE_LIST;",
        "PRAGMA module_list; SELECT * FROM pragma_table_info('t'); PRAGMA module_list;",
        "PRAGMA table_xinfo(pragma_table_info);PRAGMA module_list;",
        "BEGIN; SELECT name FROM pragma_table_list; ROLLBACK; PRAGMA module_list;",
        "SELECT * FROM pragma_table_info('t') LIMIT 0;PRAGMA module_list;",
        "SELECT * FROM pragma_module_list; SELECT * FROM pragma_database_list LIMIT 0; PRAGMA module_list;",
        "PRAGMA table_info(pragma_table_xinfo); SELECT * FROM pragma_module_list;",
        "SELECT * FROM json_each('[1,2]');PRAGMA module_list;",
        "PRAGMA empty_result_callbacks=on;PRAGMA empty_result_callbacks;PRAGMA empty_result_callbacks=off;PRAGMA empty_result_callbacks;",
        "PRAGMA hard_heap_limit; PRAGMA soft_heap_limit; PRAGMA writable_schema;",
        "select name,hidden from pragma_table_xinfo('json_tree') order by cid;",
        "select * from pragma_pragma_list(99);",
        "select * from pragma_table_xinfo('t','unknown');",
        "SELECT name FROM pragma_table_info WHERE arg='t';",
        "SELECT name FROM pragma_index_list WHERE arg='u';",
        "SELECT * FROM pragma_table_list WHERE arg='t';",
        "SELECT schema,name FROM pragma_table_list WHERE schema='main' AND type='table' ORDER BY name;",
        "SELECT rowid, name, arg FROM pragma_table_info WHERE arg IN ('u','t','t');",
        "SELECT rowid, name, arg FROM pragma_table_info WHERE arg='u' OR arg='t';",
        "SELECT name FROM pragma_table_info WHERE 't'=arg;",
        "SELECT name FROM pragma_table_info WHERE schema='main' AND arg='t';",
        "SELECT name FROM pragma_table_info('t') WHERE schema='main';",
        "SELECT name FROM pragma_table_info('t') WHERE arg='u';",
        "SELECT name FROM pragma_table_info WHERE arg='t' and cid=1;",
        "SELECT name, schema FROM pragma_table_list WHERE schema='main' ORDER BY name;",
        "SELECT name FROM pragma_table_info AS p WHERE p.arg='t';",
        "SELECT * FROM pragma_cache_size WHERE schema='main';",
        "SELECT * FROM pragma_cache_size WHERE schema='temp';",
        "SELECT name FROM pragma_table_info WHERE arg IN ('t');",
    ]
    for j,q in enumerate(tests):
        yield 'query-'+str(j),[compare.Step(seed),compare.Step(q,('-header','-quote'),stdin=True),compare.Step("PRAGMA module_list; PRAGMA quick_check;")]
if __name__=='__main__':raise SystemExit(reopen_check.main("pragma-interfaces",cases(),"pragma-interfaces.json"))
