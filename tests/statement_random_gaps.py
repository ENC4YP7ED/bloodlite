"""Separate investigation of plan-dependent stmtrand traversal. Run with
python3 -B tests/statement_random_gaps.py /path/to/sqlite3 linux-x86_64/bloodlite out.json.
The ordinary regression suite remains in tests/statement_random.py.
"""
import sys, hashlib, json
from pathlib import Path
import tempfile, os, subprocess
exes = [Path(p).resolve() for p in sys.argv[1:3]]
cases = [
 "SELECT stmtrand(2),(SELECT stmtrand(9) FROM t LIMIT 1),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) WHERE 0),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) WHERE 1),stmtrand();",
 "SELECT stmtrand(1), (SELECT stmtrand(2) FROM t WHERE x=5),stmtrand();",
 "SELECT stmtrand(3),(SELECT stmtrand(1) UNION ALL SELECT stmtrand(2)),stmtrand();",
 "SELECT stmtrand(1) FROM t WHERE stmtrand(2)>0;",
 "SELECT x,stmtrand(1) FROM t WHERE stmtrand(x)%2=0;",
 "SELECT x,stmtrand(1) FROM t ORDER BY stmtrand(2);",
 "SELECT x,stmtrand(1) FROM t ORDER BY x DESC LIMIT 1;",
 "SELECT x,stmtrand(1) FROM t LIMIT 1 OFFSET 2;",
 "SELECT x,stmtrand(9),sum(stmtrand(2)) OVER() FROM t;",
 "SELECT stmtrand(x),sum(stmtrand(2)) FROM t GROUP BY x;",
 "SELECT stmtrand(x),stmtrand() FROM t WHERE x IN (SELECT stmtrand(4) FROM t);",
 "SELECT x,stmtrand(x),stmtrand() FROM t JOIN (SELECT 1 UNION ALL SELECT 2);",
 "WITH c(a) AS (SELECT stmtrand(23)) SELECT stmtrand(2),a,stmtrand() FROM c;",
 "SELECT stmtrand(1),tryeval('SELECT stmtrand(2)'),stmtrand();",
 "CREATE TABLE u(y); INSERT INTO u VALUES(stmtrand(8)),(stmtrand(9)) RETURNING y,stmtrand();",
 "CREATE TABLE u(y); INSERT INTO u SELECT stmtrand(x) FROM t RETURNING y,stmtrand();",
 "SELECT stmtrand(x) FROM t WHERE x=5;",
 "SELECT stmtrand(42),stmtrand(2) FROM t WHERE rowid=3;",
 "SELECT (SELECT stmtrand(1)) FROM t LIMIT 2;",
 "SELECT (SELECT stmtrand(t.x)),stmtrand() FROM t;",
 "SELECT (SELECT stmtrand(1) AS v),stmtrand() FROM t;",
 "SELECT stmtrand(1),EXISTS(SELECT stmtrand(3) FROM t),stmtrand() FROM t;",
 "SELECT stmtrand(1),stmtrand(stmtrand(2)),stmtrand();",
 "SELECT stmtrand(1),stmtrand(CAST('4' AS BLOB)),stmtrand();",
 "SELECT stmtrand(42),stmtrand(9),stmtrand(),stmtrand(10) FROM t UNION ALL SELECT 0,0,0,0;",
 "SELECT stmtrand(9) AS a FROM t ORDER BY a DESC LIMIT 2;",
 "PRAGMA trusted_schema=ON;CREATE TABLE u(x,y DEFAULT(stmtrand(2))); INSERT INTO u(x) VALUES(2),(3);SELECT * FROM u;",
 "CREATE TEMP TABLE u(y); INSERT INTO u VALUES(stmtrand(9)),(stmtrand()); SELECT * FROM u;",
 "SELECT stmtrand(4),stmtrand(),stmtrand(),stmtrand(),stmtrand(),stmtrand() FROM t;"
]
def run(e,d,sql):
 p=subprocess.run([e,':memory:'],cwd=d,env=dict(os.environ,HOME=d,LC_ALL='C',TZ='UTC'),input=('CREATE TABLE t(x); INSERT INTO t VALUES(4),(5),(6),(7);\n'+sql+'\n').encode(),capture_output=True,timeout=10)
 return p.returncode,p.stdout,p.stderr
def result(exe, sql):
    with tempfile.TemporaryDirectory() as d:
        code,out,err=run(exe,d,sql)
        return dict(code=code,out_hex=out.hex(),err_hex=err.hex(),
                    files={p.name:p.read_bytes().hex() for p in Path(d).iterdir() if p.is_file()})


if exes[0].samefile(exes[1]):
    raise SystemExit('Use independent executables.')
version=subprocess.check_output([exes[0], '-version']).decode().strip()
if not version.startswith('3.55.0 '):
    raise SystemExit('Expected pinned SQLite 3.55.0')
reports=[]
for i,sql in enumerate(cases):
    expected,actual=[result(exe,sql) for exe in exes]
    diff=[k for k in expected if expected[k]!=actual[k]]
    if expected['code'] not in (0,1):diff.append('reference error')
    reports.append(dict(sql=sql, expected=expected, actual=actual, differences=diff))
    if diff:print(i, diff, sql)
passed=sum(not r['differences'] for r in reports)
out=dict(version=version,sha256=[hashlib.sha256(e.read_bytes()).hexdigest() for e in exes],
         passed=passed,total=len(cases),cases=reports)
if len(sys.argv)>3:
    Path(sys.argv[3]).write_text(json.dumps(out,indent=2)+'\n')
print(f"{passed}/{len(cases)} exact statement-random plan cases")
raise SystemExit(int(passed!=len(cases)))
