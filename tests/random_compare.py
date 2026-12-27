"""Never compare independently generated random output. Compare exact CLI
diagnostics and deterministic observations first, then test stream variation."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile


def cases():
    yield "catalog", "SELECT name,builtin,type,enc,narg,flags FROM pragma_function_list WHERE name IN ('random','randomblob') ORDER BY 1;"
    yield "integer", "SELECT typeof(random()),typeof(RaNdOm()),length(hex(randomblob(16))),typeof(randomblob(1));"
    for i, size in enumerate(("NULL", "-9223372036854775808", "-11", "0", "1", "3.75", "'7abc'", "15", "63", "64", "65", "257", "1024", "4097", "65537")):
        yield f"size-{i}", f"SELECT length(randomblob({size})),typeof(randomblob({size}));"
    for i,call in enumerate(("random(1)", "randomblob()", "randomblob(1,2)", "randomblob(1000000001)")):
        yield f"arity-size-{i}", "SELECT "+call+";"
    yield "generated-column", "CREATE TABLE t(x, y INTEGER GENERATED ALWAYS AS (random()));"
    yield "generated-blob", "CREATE TABLE t(x, y BLOB AS (randomblob(3)) STORED);"
    yield "aggregate", "CREATE TABLE t(x); INSERT INTO t VALUES(1),(2),(3); SELECT count(random()),sum(length(randomblob(x))) FROM t;"
    yield "short-circuit", "SELECT coalesce(7,randomblob(1000000001)),CASE WHEN 0 THEN random() ELSE 1 END;"
    yield "order", "CREATE TABLE t(x); INSERT INTO t VALUES(1),(2),(3); SELECT x FROM t ORDER BY random() LIMIT 0;"
    yield "default", "CREATE TABLE t(x DEFAULT (random()),y DEFAULT (randomblob(3))); INSERT INTO t DEFAULT VALUES; SELECT typeof(x),length(y) FROM t;"
    yield "trigger", "CREATE TABLE t(x); CREATE TABLE a(y); CREATE TRIGGER tr AFTER INSERT ON t BEGIN INSERT INTO a VALUES(randomblob(12)); END; INSERT INTO t VALUES(1); SELECT length(y) FROM a;"


def run(exe, sql, db=':memory:'):
    p=subprocess.run([exe, "-quote", str(db), sql],capture_output=True,timeout=12)
    return p.returncode,p.stdout,p.stderr


def main(reference,candidate,path):
    report={'cases':[], 'failures':[], 'invariants':{}}
    for name,q in cases():
        a,b=(run(exe,q) for exe in (reference,candidate))
        if a!=b or a[0] not in (0,1):
            report['failures'].append([name,q,str(a)[:350],str(b)[:350]])
        else:
            report['cases'].append(name)
    for key,exe in [('reference',reference),('candidate',candidate)]:
        draws=set()
        for attempt in range(3):
            values=",".join(f"({i})" for i in range(128))
            q="CREATE TABLE t(x);INSERT INTO t VALUES"+values+";SELECT random(),hex(randomblob(24)) FROM t;"
            rc,out,err=run(exe,q)
            if rc or err:raise AssertionError((key,rc,err[:200]))
            for line in out.decode().splitlines():
                integer,blob=line.split(',')
                if not -(2**63)<int(integer)<2**63 or len(bytes.fromhex(blob.strip("'")))!=24:raise AssertionError(line)
                draws.add((int(integer),blob))
        if len(set(i for i,_ in draws))!=384 or len(set(b for _,b in draws))!=384:raise AssertionError("repeated samples")
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'state.db'
            assert run(exe, "CREATE TABLE t(x DEFAULT (randomblob(3)));", db)==(0,b'',b'')
            assert run(exe, "INSERT INTO t DEFAULT VALUES; SELECT length(x) FROM t;", db)==(0,b'3\n',b'')
        report['invariants'][key]=dict(samples=len(draws),reopen=True)
    Path(path).write_text(json.dumps(report,indent=2)+'\n')
    print(len(report['cases']),"exact;",len(report['failures']),"different;",report['invariants'])
    return int(bool(report['failures']))


if __name__=="__main__":
    raise SystemExit(main(*sys.argv[1:]))
