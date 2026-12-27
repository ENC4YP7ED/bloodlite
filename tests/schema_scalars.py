"""Black-box shell metadata and formatting checks. The oracle is test-only."""
import compare
import reopen_check


def quoted(s):
    return "'" + s.replace("'", "''") + "'"


def query(sql):
    return compare.Step(sql, ('-quote', '-header'))


def cases():
    for name in ('json_each', 'JSON_TREE', 'jsonb_each', 'jsonb_tree',
                 'generate_series', 'completion', 'fsdir', 'pragma_table_list',
                 'pragma_table_info', 'pragma_table_xinfo', 'pragma_index_list',
                 'pragma_index_info', 'pragma_index_xinfo', 'pragma_function_list',
                 'pragma_module_list', 'pragma_foreign_key_list', 'pragma_database_list',
                 'sqlite_schema', 'sqlite_master', 'sqlite_temp_master', 'missing', ''):
        yield 'describe-' + name, [query(f'SELECT shell_module_schema({quoted(name)});')]
    yield 'schema-values', [query('SELECT shell_module_schema(NULL), shell_module_schema(1), shell_module_schema(1.25);')]
    ddl = ('CREATE TABLE [drop]([select] TEXT,[1st] BLOB,[a b],[foo],[x.y]);'
           'CREATE VIEW v AS SELECT * FROM [drop];'
           'CREATE VIEW v2(x,y) AS SELECT [1st],foo FROM [drop];')
    scan = ('SELECT name, shell_module_schema(name) FROM sqlite_schema ORDER BY name;'
            "SELECT shell_module_schema('DROP'),shell_module_schema('V2'),shell_module_schema('main.drop');")
    yield 'table-view-reopen', [query(ddl+scan), query(scan), query('ALTER TABLE [drop] ADD COLUMN z;' + scan), query(scan)]
    yield 'generated', [query("CREATE TABLE t(x,y AS (x*2), z AS(x+1) STORED); SELECT shell_module_schema('t');")]
    yield 'shadow', [query("CREATE TABLE json_each(a,b);SELECT shell_module_schema('JSON_EACH');")]
    yield 'recompute', [query("CREATE TABLE a(x);SELECT shell_module_schema('a');DROP TABLE a;SELECT shell_module_schema('a');")]
    yield 'register', [query("SELECT shell_module_schema('json_each');PRAGMA module_list;SELECT capable('json_each');")]
    yield 'discover', [query("SELECT name,capable(name) FROM pragma_module_list ORDER BY 1;")]
    for cap in ('NULL', '1', '12.3', "x'616273'", "'abs'", "'MAX'", "'COUNT'", "'json'",
                "'regexp'", "'row_number'", "'hello'", "'json_each'", "'fsdir'", "'completion'",
                "'generate_series'", "'capable'", "'shell_module_schema'", "' concat '", "'abs()'"):
        yield 'cap-' + cap, [query('SELECT capable('+cap+');')]
    for j, value in enumerate(('NULL', '42', '1.234', "x'412042'", "''", "'    '",
                               "' CREATE TABLE   t  ( i INT , x CHAR(5)  ) ; '",
                               "'create view v AS   SELECT  1'",
                               "'CREATE TRIGGER x  ON t'",
                               "'CREATE UNIQUE INDEX   i ON t  ( x , y )'",
                               "'CREATE TABLE   yourtable  (  id INTEGER PRIMARY KEY, name TEXT DEFAULT 5 , a varchar(12), b CHAR(6), x INTEGER NOT NULL  )'",
                               "'CREATE TABLE t([odd name] TEXT NOT NULL, x TEXT DEFAULT ''a, b'', b INTEGER CHECK(b IN (1, 2, 3)))'")):
        yield f'format-{j}', [query('SELECT '+','.join('shell_format_schema('+value+','+flag+')' for flag in ('1', '0', '-1', '2', '3', 'NULL', "'1a'"))+';')]
    for j, ddl in enumerate([
            'hi\n there', 'hi \n there', 'foo /*  bar  */ baz',
            'foo  ( a ,    b,  c ( 2 ,   3  ) )    ;  ',
            'CREATE TEMP VIEW   t AS select   1', 'a  b ;  c d',
            'create table '+ 'a'*70 + " ('a,b', c);",
            'create table '+ 'a'*70 + " (a,   b ) VALUES (1, 2);",
            'create table '+ 'a'*70 + " (x\n, y);",
            *('a(' + 'b'*n + ',c)' for n in range(70,80))]):
        yield f'whitespace-{j}', [query("SELECT shell_format_schema("+quoted(ddl)+",1);")]
    for func,n in [('capable',1),('shell_module_schema',1),('shell_format_schema',2)]:
        for i in [n-1,n+1]:
            yield f'arity-{func}-{i}', [query(f'SELECT {func}('+','.join(['1']*i)+');')]
    yield 'metadata', [query("SELECT * FROM pragma_function_list WHERE name IN ('shell_format_schema','capable','shell_module_schema') ORDER BY 1;")]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('schema-scalars', cases(), 'schema-scalars.json'))
