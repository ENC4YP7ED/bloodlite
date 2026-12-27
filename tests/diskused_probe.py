#!/usr/bin/env python3
"""Black-box diskused() probes. Supply the pinned oracle, subject CLI and JSON output."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PIN = "cff8823697f67068f11eb2ca988a875c3c3b839895f6ac35635df0f7a14f8072"
TOKEN = re.compile(rb"(?<=temp\.diskused)[0-9a-f]{32}\b")
WIN_PIN = '896caa42173753d777b88a3c58868497b7dcf8d8570bc5b33ff34a36943dbd65'
REPEATS = 3
PORTABLE = '--portable' in sys.argv[1:]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def cases():
    yield "signature", "SELECT name,builtin,type,enc,narg,flags FROM pragma_function_list WHERE name='diskused';"
    yield "module", "SELECT count(*) FROM pragma_module_list WHERE name='dbstat';"
    yield "no-dbstat", "SELECT * FROM dbstat('main');"
    yield "no-args", "SELECT diskused();"
    yield "two-args", "SELECT diskused('a','b');"
    for label, expr in (
        ("missing", "'absent'"), ("empty", "''"), ("null", "NULL"),
        ("main", "'main'"), ("mixed", "'mAiN'"), ("temp", "'temp'"), ("temp-upper", "'TEMP'"),
        ("space", "' main'"), ("trailing", "'main '"), ("file-name", "'probe.db'"),
        ("memory-name", "':memory:'"), ("path", "'.'"), ("integer", "1"), ("real", "1.5"),
        ("negative", "-1"), ("zero", "0"), ("empty-blob", "X''"), ("blob", "X'6D61696E'"),
        ("blob-temp", "X'74656D70'"), ("nul-main", "'main'||char(0)||'x'"),
        ("nul-temp", "'temp'||char(0)||'x'"), ("unicode", "'Δ'"),
    ):
        yield label, f"SELECT typeof(diskused({expr})),quote(diskused({expr}));"
    yield "materialized-temp", "CREATE TEMP TABLE t(z); SELECT diskused('TeMp');"
    yield "attached", "ATTACH ':memory:' AS aux; SELECT diskused('AUX');"
    yield "attached-number", "ATTACH ':memory:' AS '1'; SELECT diskused(1);"
    yield "detached", "ATTACH ':memory:' AS aux; DETACH aux; SELECT diskused('aux');"
    yield "shadow", "CREATE TABLE dbstat(name TEXT); SELECT diskused('main');"
    yield "view", "CREATE VIEW v AS SELECT diskused('x'); SELECT * FROM v;"
    yield "check", "CREATE TABLE t(k INT CHECK (diskused('x')));"
    yield "generated", "CREATE TABLE t(k INT,v TEXT AS (diskused(k)));"
    yield "expression-index", "CREATE TABLE t(k); CREATE INDEX ix ON t(diskused(k));"
    yield "trigger", "CREATE TABLE t(k); CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT diskused('x'); END; INSERT INTO t VALUES(2);"
    yield "short-circuit", "SELECT CASE WHEN 0 THEN diskused('main') ELSE 'ok' END;"
    yield "dead-branch", "SELECT diskused('main') WHERE 0;"
    yield "rows", "WITH t(v) AS (VALUES('temp'),('unknown')) SELECT diskused(v) FROM t ORDER BY v;"
    yield "readonly-main", "PRAGMA query_only=ON; SELECT diskused('main');"
    yield "readonly-missing", "PRAGMA query_only=ON; SELECT diskused('absent');"
    yield "readonly-temp", "PRAGMA query_only=ON; SELECT diskused('temp');"
    yield "renamed", "ATTACH ':memory:' AS 'db name'; SELECT diskused('DB NAME');"
    yield "file-main", "CREATE TABLE t(k INTEGER PRIMARY KEY); INSERT INTO t VALUES(5); SELECT diskused('main');"
    yield "file-missing", "CREATE TABLE t(k INTEGER PRIMARY KEY); INSERT INTO t VALUES(5); SELECT diskused('probe.db');"
    yield "file-tx", "BEGIN; CREATE TABLE t(x); SELECT diskused(NULL); COMMIT;"
    yield "file-temp", "CREATE TABLE t(x); SELECT diskused('temp');"


def run(cli, name, sql):
    with tempfile.TemporaryDirectory() as work:
        db = 'probe.db' if name.startswith('file-') else ':memory:'
        args = [cli, '-newline', chr(30)] if PORTABLE else [cli]
        p = subprocess.run([*args,db,sql], cwd=work, capture_output=True, timeout=10)
        if p.returncode not in (0, 1):
            raise RuntimeError(f"{name} exited with {p.returncode}")
        images = {f.name: f.read_bytes() for f in Path(work).iterdir() if f.is_file()}
        return dict(code=p.returncode, stdout=p.stdout, stderr=p.stderr, files=images)


def record(row):
    err = row['stderr']
    return dict(code=row['code'], stdout=row['stdout'].decode(errors='replace'),
                stdout_sha=digest(row['stdout']), stderr_head=err.partition(b'\n')[0].decode(errors='replace'),
                stderr_len=len(err), stderr_sha=digest(err),
                temporary_ids=[x.decode() for x in TOKEN.findall(err)],
                stderr_shape_sha=digest(TOKEN.sub(b'<id>', err)),
                files={name: digest(raw) for name,raw in row['files'].items()})


def main():
    if PORTABLE:
        sys.argv.remove('--portable')
    if len(sys.argv)!=4:
        raise SystemExit('python3 diskused_probe.py ORACLE CLI REPORT.json [--portable]')
    ref, cli, out = [Path(p).resolve() for p in sys.argv[1:]]
    pin=WIN_PIN if os.name=='nt' else PIN
    if digest(ref.read_bytes()) != pin or ref.samefile(cli):
        raise SystemExit('Expected pinned SQLite 3.55.0 and a distinct subject executable.')
    os.environ.update(TZ='UTC', LC_ALL='C', LANG='C')
    rows = []
    for name, sql in cases():
        a = [run(ref,name,sql) for _ in range(REPEATS)]
        b = [run(cli,name,sql) for _ in range(REPEATS)]
        unstable = [k for k in a[0] if any(v[k] != a[0][k] for v in a)]
        changed = [k for k in b[0] if any(v[k] != b[0][k] for v in b)]
        different = [k for k in a[0] if any(x[k] != y[k] for x,y in zip(a,b))]
        ar, br = list(map(record,a)), list(map(record,b))
        token_only = unstable == ['stderr'] and all(x['temporary_ids'] for x in ar) and len({x['stderr_shape_sha'] for x in ar}) == 1
        shape = token_only and changed==['stderr'] and different==['stderr'] and all(
            TOKEN.sub(b'<id>',x['stderr'])==TOKEN.sub(b'<id>',y['stderr']) and
            len(TOKEN.findall(x['stderr']))==len(TOKEN.findall(y['stderr']))==1 for x,y in zip(a,b))
        eol = different==['stderr'] and not (unstable or changed) and all(
            x['stderr'].replace(b'\r\n',b'\n')==y['stderr'] for x,y in zip(a,b))
        rows.append(dict(name=name,matched_except_identifier=shape,diagnostic_line_endings_only=eol,sql=sql,oracle=ar,subject=br,reference_unstable=unstable,
                         subject_unstable=changed,differences=different,only_temp_ids_vary=token_only,
                         exact=not (unstable or changed or different)))
    summary = dict(total=len(rows), deterministic=sum(not r['reference_unstable'] for r in rows),
                   exact=sum(r['exact'] for r in rows), token_only=sum(r['only_temp_ids_vary'] for r in rows),
                   same_except_identifier=sum(r['matched_except_identifier'] for r in rows),
                   line_endings_only=sum(r['diagnostic_line_endings_only'] for r in rows))
    out.write_text(json.dumps(dict(reference=pin,portable=PORTABLE,subject=digest(cli.read_bytes()),repeats=REPEATS,
                                   summary=summary,cases=rows),indent=2)+'\n',encoding='utf-8')
    print(summary)
    for r in rows:
        a,b = r['oracle'][0],r['subject'][0]
        print(r['name'],a['code'],repr(a['stdout'] or a['stderr_head']),','.join(r['differences']) or 'match')
    if PORTABLE:
        return int(summary['exact']+summary['line_endings_only']!=summary['deterministic'])
    for who in ('oracle','subject'):
        ids=[t for r in rows for p in r[who] for t in p['temporary_ids']]
        if len(set(ids))!=len(ids) or len(ids)!=REPEATS*summary['token_only']:
            return 1
    return int(summary['exact']!=summary['deterministic'] or summary['same_except_identifier']+summary['exact']!=len(rows))


if __name__ == '__main__':
    raise SystemExit(main())
