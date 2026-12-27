"""One-statement rowid lookups, CLI flags, fallback and restart."""
import point_series
from narrow_read import schema


def cases():
    modes = [[], ['-header', '-csv'], ['-separator','~'], ['-readonly','-quote'],
             ['-header','-column'], ['-json'], ['-list','-nullvalue','N/A'], ['-quote']]
    for k, kind in enumerate(('', 'mixed', 'legacy', 'shuffle', 'fragmented', 'computed', 'utf16', 'index')):
        queries = []
        for j, cols in enumerate(("id", "*", "t.x,tag", "tag AS label, id AS code", "id,x,tag", "rowid, _rowid_, oid", "t.*", "x+1")):
            for n, key in enumerate(("2", "999", "-1", "002")):
                queries.append((f"SELECT {cols} FROM t WHERE id={key};",modes[(k+j+n)%len(modes)]))
        yield kind or 'main', schema([512,1024,4096][k%3],85,kind), queries
    yield 'shadow', "CREATE TABLE t(id INTEGER PRIMARY KEY,rowid INTEGER,x TEXT); INSERT INTO t VALUES(2,7,'ok'),(3,7,'dup');",[
        'SELECT id FROM t WHERE rowid=7;', 'SELECT x FROM t WHERE rowid=3;', 'SELECT x FROM t WHERE oid=2;',
        'SELECT x FROM t WHERE id=2 LIMIT 0;', 'SELECT x FROM t WHERE id=2 ORDER BY id;', 'SELECT bad FROM t WHERE id=1;']


if __name__ == '__main__':
    point_series.cases=cases
    raise SystemExit(point_series.main())
