#!/usr/bin/env python3
"""Compare raw VALUES effects, including reopen and errors, with external SQLite."""
import random,subprocess,sys,tempfile
from pathlib import Path

def cases():
    atoms=[
        '0','+0','-0','-1','+1','+ 32','- /*neg*/ 43','0031','+000003','123456789012345678',
        '-999999999999999999','9223372036854775807','-9223372036854775808','9223372036854775808',
        '-9223372036854775809','0xFFFFFFFFFFFFFFFF','0x1f','-0xa','0X0A','1_000','123_000_123',
        '.5','1.','-2.125','+2.5e-2','1e9','1e-20','1e-500','-0.0','+0.0','NULL','TRUE','false',
        "''","'two,columns'","'Du''s'","'Straße 你好 😁'","'  leading  '","'0012'","'TRUE'",
        "'a\nb'","'(''x'')'","X''","x'4142'","x'00FF10'",'?',':value','@ab','$hello','?1','?32766',
        '5+1','-4*5','2 BETWEEN 1 AND 3','(42)','(1+2)*3',"upper('Cat')","'abc' || 'def'",
        "1 COLLATE nocase",'~12','NOT NULL','0 IS FALSE','TRUE IS NOT FALSE','NULL IS NULL',
        "CASE WHEN 1 THEN 'x' ELSE 7 END","CAST('454' AS INTEGER)", "printf('%04d',12)",
    ]
    for item in atoms:
        yield 'one',f"CREATE TABLE t(v); INSERT INTO t VALUES ({item}) RETURNING quote(v),typeof(v);"
    for item in ['?0','?32767','1__2','0x','00a','1+','1 2','2 AS a','9223372036854775809+',
                 '0xFFFFFFFFFFFFFFFFF',"x'0'","X'gh'","abs(-9223372036854775808)",'nosuch','(1,2)']:
        yield 'error',f"CREATE TABLE t(v); INSERT INTO t VALUES (1),({item}),(3);"
    # The unclosed token reaches EOF after the final newline. This separately
    # exercises the lexer's diagnostics, before VALUES can accept the row.
    if '--lexer' in sys.argv[3:]:
        yield 'lexer', "CREATE TABLE t(v); INSERT INTO t VALUES (1),('unterminated),(3);"
    for decl in ['','NUMERIC','TEXT','INTEGER','REAL','BLOB']:
        for group in range(3):
            vals=atoms[group::3]
            yield 'affinity','CREATE TABLE t(v '+decl+'); INSERT INTO t VALUES '+','.join('('+v+')' for v in vals)+';'
    for k in (1,9,57,1000,10000):
        rnd=random.Random(k)
        rows=','.join(f"({i},{rnd.randrange(-100000,100000)},'a {i}''s',{rnd.randrange(100)})" for i in range(k))
        yield 'many', 'BEGIN; CREATE TABLE t(k INTEGER PRIMARY KEY,n INTEGER,label TEXT,d NUMERIC); INSERT INTO t VALUES '+rows+'; COMMIT;'
    for stmt in [
        "INSERT INTO t VALUES(1,'x'),(2,'z'),(1,'a') ON CONFLICT(k) DO UPDATE SET v=excluded.v RETURNING *;",
        "INSERT INTO t VALUES(1,'ok'),(2,NULL),(3,'three');",
        "INSERT OR IGNORE INTO t VALUES(1,NULL),(1,'chosen'),(2,NULL),(3,'three');",
        "INSERT INTO t VALUES(1,'a' || 'b'),(2,'b'),(3-'0','c') RETURNING *;",
        "INSERT INTO t VALUES(?,'a'),(?,'b'),(?,'c') RETURNING *;",
        "INSERT INTO t VALUES(1,'a'),(2,'b'),(3,'c'),;",
        "INSERT INTO t VALUES(1,'first'),(2,);",
        "INSERT INTO t VALUES(1,'first'),(2,'x' COLLATE nocase);",
        "INSERT INTO t VALUES(1,2/* ),( */),(2,'x') RETURNING *;",
    ]:yield 'mixed','CREATE TABLE t(k INTEGER PRIMARY KEY,v TEXT NOT NULL); '+stmt

def probe(exe,sql):
    with tempfile.TemporaryDirectory() as path:
        results=[]
        for script in [sql,'.mode quote\nSELECT * FROM t; PRAGMA integrity_check;']:
            p=subprocess.run([exe,'case.db'],input=(script+'\n').encode(),cwd=path,capture_output=True,timeout=12)
            files={f.name:f.read_bytes() for f in Path(path).iterdir() if f.is_file()}
            results.append((p.returncode,p.stdout,p.stderr,files))
        return results

if __name__=='__main__':
    a,b=[Path(x).resolve() for x in sys.argv[1:3]]
    total=hits=0
    for group,sql in cases():
        total+=1
        left,right=probe(a,sql),probe(b,sql)
        if left==right:
            hits+=1
            continue
        print(group,sql[:145])
        for i,(ref,got) in enumerate(zip(left,right)):
            for label,x,y in zip(('status','stdout','stderr','files'),ref,got):
                if x!=y:print(i,label,repr(x)[:140],repr(y)[:140])
    print(f'{hits}/{total} exact literal VALUES cases')
    raise SystemExit(hits!=total)
