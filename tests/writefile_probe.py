#!/usr/bin/env python3
"""Linux differential probe for shell writefile(). JSON goes to stdout.

Run with Python 3.10+ and two trusted, distinct CLIs:
    python3 writefile_probe.py /path/to/oracle/sqlite3 /path/to/bloodlite

No SQL, database path, filename, mode or payload is taken from the caller.
Each CLI gets a fresh disposable working directory for each history. Steps
within a history reopen the same database in successive CLI processes.
"""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from typing import NamedTuple

PIN = "cff8823697f67068f11eb2ca988a875c3c3b839895f6ac35635df0f7a14f8072"
REPEATS = 2
PRIVATE = sys.argv[3:]==["--private"]
MASK = 0o077 if PRIVATE else 0o022
DB = "probe.db"
OUT = "out.bin"
OLD = b"old-content-to-truncate\x00\xff\n"
ONE = "SELECT writefile('out.bin',X'00FF410A');"
CREATE = "CREATE TABLE t(id INTEGER PRIMARY KEY, payload BLOB); INSERT INTO t VALUES(1,X'4131');"
INSPECT = "SELECT id,hex(payload) FROM t ORDER BY id; PRAGMA integrity_check;"
FIXTURES = {OUT: OLD, "block.bin": b"regular file\n"}
NAMES = {DB, DB+"-journal", DB+"-wal", DB+"-shm", OUT, "second.bin", "block.bin"}


class Step(NamedTuple):
    sql: str
    stdin: bool = False
    flags: tuple = ()


class History(NamedTuple):
    name: str
    steps: tuple
    files: tuple = ()
    mtime: int | None = None


def histories():
    for name, sql in (
        ("signature", "SELECT name,builtin,type,enc,narg,flags FROM pragma_function_list WHERE name='writefile' ORDER BY narg;"),
        ("arity-zero", "SELECT writefile();"),
        ("arity-one", "SELECT writefile('out.bin');"),
        ("arity-five", "SELECT writefile('out.bin','ok',33152,946684800,0);"),
        ("null-name", "SELECT writefile(NULL,'ok');"),
        ("new-blob", ONE),
        ("case-insensitive", "SELECT WrItEfIlE('out.bin','abc');"),
        ("utf8", "SELECT writefile('out.bin','Grüße, 東京 🍒');"),
        ("text-nul", "SELECT writefile('out.bin','A'||char(0)||'B');"),
        ("embedded-lf", "SELECT writefile('out.bin','x'||char(13,10)||'y');"),
        ("integer", "SELECT writefile('out.bin',-1234567);"),
        ("real", "SELECT writefile('out.bin',2.125);"),
        ("empty-text", "SELECT writefile('out.bin','');"),
        ("empty-blob", "SELECT writefile('out.bin',X'');"),
        ("null-data", "SELECT writefile('out.bin',NULL);"),
        ("binary-range", "SELECT writefile('out.bin',X'00018081FEFF0000');"),
        ("large-blob", "SELECT writefile('out.bin',zeroblob(131073));"),
        ("type", "SELECT typeof(writefile('out.bin',X'FF00'));"),
        ("before-after", "SELECT changes(),total_changes();"+ONE+"SELECT changes(),total_changes();"),
        ("same-statement", "SELECT writefile('out.bin','first'),writefile('out.bin','two');"),
        ("different-files", "SELECT writefile('out.bin','abc'),writefile('second.bin',X'80FF');"),
        ("many-rows", "WITH vals(x) AS (VALUES('a'),('bbb'),('cc')) SELECT writefile('out.bin',x) FROM vals;"),
        ("dead-branch", "SELECT CASE WHEN 0 THEN writefile('out.bin','no') ELSE 'ok' END;"),
        ("filtered", "SELECT writefile('out.bin','no') WHERE 0;"),
        ("query-only", "PRAGMA query_only=ON;"+ONE),
        ("explain-only", "EXPLAIN QUERY PLAN "+ONE),
        ("mode-0600", "SELECT writefile('out.bin','ok',33152);"),
        ("mode-0644", "SELECT writefile('out.bin','ok',33188);"),
        ("plain-0600", "SELECT writefile('out.bin','ok',384);"),
        ("read-after-write", ONE+"SELECT hex(readfile('out.bin'));"),
    ):
        yield History(name, (Step(sql),))
    for label, expr in (
        ("short", "X'AA'"), ("long", "zeroblob(65537)"), ("empty", "X''"),
        ("null", "NULL"), ("text", "'replaced'"), ("mode", "X'010203',33188"),
    ):
        yield History("overwrite-"+label, (Step(f"SELECT writefile('out.bin',{expr});"),), (OUT,))
    for label, opts in (("default",""), ("mode",",33152"), ("timestamp",",33152,946684800")):
        # A regular file as the parent guarantees ENOTDIR without permissions tricks.
        query = f"SELECT writefile('block.bin/out.bin','abc'{opts});"
        yield History("blocked-"+label, (Step(query),), ("block.bin",))
    for label, files in (("new", ()), ("existing", (OUT,))):
        sql = "SELECT writefile('out.bin',X'00FF',33188,946684800);"
        yield History("mtime-"+label, (Step(sql),), files, 946684800)
    for label, finish in (
        ("commit","COMMIT;"),
        ("rollback","ROLLBACK;"),
        ("close-active",""),
        ("savepoint","ROLLBACK TO s; RELEASE s; COMMIT;"),
    ):
        start = "BEGIN;" + ("SAVEPOINT s;" if label=="savepoint" else "")
        change = "UPDATE t SET payload=X'00FF' WHERE id=1; SELECT writefile('out.bin',payload) FROM t;"
        yield History("tx-"+label, (Step(CREATE), Step(start+change+finish), Step(INSPECT)), (OUT,))
    yield History("reopen-overwrite", (Step(ONE), Step("SELECT writefile('out.bin','z');"),
                                       Step("SELECT hex(readfile('out.bin'));")))
    yield History("read-only-db", (Step(CREATE), Step(ONE, flags=("-readonly",)), Step(INSPECT)))
    yield History("safe-shell", (Step(CREATE), Step(ONE, flags=("-safe",)), Step(INSPECT)))
    yield History("after-error", (Step(CREATE), Step("BEGIN;"+ONE+"INSERT INTO t VALUES(1,X'00');"),
                                  Step(INSPECT)), (OUT,))
    for trust in ("OFF","ON"):
        prefix = "PRAGMA trusted_schema="+trust+";"
        for label, ddl, use in (
            ("view", "CREATE VIEW v AS SELECT writefile('out.bin',payload) AS n FROM t;",
             "SELECT * FROM v;"),
            ("trigger", "CREATE TRIGGER tr AFTER INSERT ON t BEGIN SELECT writefile('out.bin',NEW.payload); END;",
             "INSERT INTO t VALUES(2,X'FF00');"),
            ("check", "CREATE TABLE guard(k CHECK(writefile('out.bin',k)>0));",
             "INSERT INTO guard VALUES('ok');"),
            ("generated", "CREATE TABLE gen(k, n AS (writefile('out.bin',k)));",
             "INSERT INTO gen(k) VALUES('ok');"),
            ("default", "CREATE TABLE defaults(k DEFAULT (writefile('out.bin','ok')));",
             "INSERT INTO defaults DEFAULT VALUES;"),
            ("expression-index", "CREATE INDEX ix ON t(writefile('out.bin',payload));",
             "INSERT INTO t VALUES(2,X'FF00');"),
        ):
            yield History("schema-"+trust.lower()+"-"+label,
                          (Step(CREATE),Step(prefix+ddl),Step(prefix+use),Step(INSPECT)))
    for label, sql in (
        ("lines", ONE+"\nSELECT writefile('second.bin',X'FF00');\n"),
        ("multiline", "SELECT writefile(\n 'out.bin',\n X'000AFF'\n);\n"),
        ("recover", "SELECT writefile('block.bin/out.bin','err',33152);\n"+ONE+"\n"),
        ("bail", ".bail on\nSELECT writefile('block.bin/out.bin','err',33152);\n"+ONE+"\n"),
    ):
        yield History("stdin-"+label, (Step(sql,stdin=True),), ("block.bin",))


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def snapshot(root, history):
    files, metadata = {}, {}
    for entry in sorted(root.iterdir()):
        info = entry.lstat()
        if (entry.name not in NAMES or not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1 or info.st_mode & 0o7111):
            raise RuntimeError(f"Unexpected file in {history.name}: {entry.name!r}")
        files[entry.name] = entry.read_bytes()
        meta = {"mode": oct(stat.S_IMODE(info.st_mode))}
        if history.mtime is not None and entry.name == OUT:
            # Ordinary creation times are volatile. Check the exact requested
            # second including the absence of a fractional timestamp.
            meta["mtime_requested_ns"] = history.mtime * 1_000_000_000
            meta["mtime_exact"] = info.st_mtime_ns == meta["mtime_requested_ns"]
        metadata[entry.name] = meta
    return files.pop(DB, None), files, metadata


def replay(exe, history):
    rows = []
    with tempfile.TemporaryDirectory(prefix="writefile-") as directory:
        root = Path(directory).resolve()
        for name in history.files:
            target = root / name
            with target.open("xb") as f:
                f.write(FIXTURES[name])
            target.chmod(0o600)
        # No inherited shell initialization or user-selected SQLite temp path.
        env = dict(HOME=".", TMPDIR=".", SQLITE_TMPDIR=".", TZ="UTC", LC_ALL="C", LANG="C")
        for step in history.steps:
            argv = [str(exe), *step.flags, DB]
            if not step.stdin:
                argv.append(step.sql)
            p = subprocess.run(argv, cwd=root, env=env, input=step.sql.encode("utf-8") if step.stdin else b"",
                               capture_output=True, timeout=10, umask=MASK)
            db, files, metadata = snapshot(root, history)
            rows.append(dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr,
                             db=db, files=files, metadata=metadata))
            if p.returncode not in (0, 1) and not (p.returncode==2 and step.flags==("-safe",)):
                raise RuntimeError(f"{history.name} exited unexpectedly with status {p.returncode}")
    return rows


def summary_bytes(blob, preview=False):
    if blob is None:
        return None
    d = dict(bytes=len(blob), sha256=digest(blob))
    if preview:
        d["prefix_hex"] = blob[:48].hex()
    return d


def record(row):
    return dict(exit=row["exit"], stdout=summary_bytes(row["stdout"]), stderr=summary_bytes(row["stderr"]),
                stdout_head=row["stdout"][:512].decode("utf-8", "backslashreplace"),
                stderr_head=row["stderr"][:512].decode("utf-8", "backslashreplace"),
                db=summary_bytes(row["db"]), files={k:summary_bytes(v, True) for k,v in row["files"].items()},
                metadata=row["metadata"])


def differences(a, b):
    return [k for k in a if a[k] != b[k]]


def check(ref, cli, history):
    reference, subject = [], []
    for _ in range(REPEATS):
        reference.append(replay(ref, history))
        subject.append(replay(cli, history))
    steps = []
    for i, step in enumerate(history.steps):
        a,b = [r[i] for r in reference], [r[i] for r in subject]
        diff = sorted({k for x,y in zip(a,b) for k in differences(x,y)})
        ru = sorted({k for x in a[1:] for k in differences(a[0],x)})
        su = sorted({k for y in b[1:] for k in differences(b[0],y)})
        row = dict(step=i+1, sql=step.sql, stdin=step.stdin, flags=step.flags,
                   sql_sha256=digest(step.sql.encode("utf-8")), expected=record(a[0]), actual=record(b[0]),
                   differences=diff, reference_unstable=ru, subject_unstable=su,
                   exact=not (diff or ru or su))
        if ru or su:
            row.update(reference_repeats=list(map(record,a)), subject_repeats=list(map(record,b)))
        steps.append(row)
    return dict(name=history.name, fixtures={n:summary_bytes(FIXTURES[n], True) for n in history.files},
                steps=steps, passed=all(s["exact"] for s in steps))


def main():
    if not sys.platform.startswith("linux") or (len(sys.argv)!=3 and not PRIVATE):
        raise SystemExit("Linux usage: python3 writefile_probe.py ORACLE CLI [--private]")
    ref,cli = (Path(s).resolve(strict=True) for s in sys.argv[1:3])
    if not ref.is_file() or not cli.is_file() or digest(ref.read_bytes()) != PIN or ref.samefile(cli):
        raise SystemExit("Supply the pinned Linux SQLite 3.55.0 oracle and a distinct subject.")
    cases = [check(ref,cli,h) for h in histories()]
    steps = [s for c in cases for s in c["steps"]]
    summary = dict(histories=len(cases), passed=sum(c["passed"] for c in cases),
                   steps=len(steps), exact_steps=sum(s["exact"] for s in steps),
                   reference_unstable=sum(bool(s["reference_unstable"]) for s in steps),
                   subject_unstable=sum(bool(s["subject_unstable"]) for s in steps),
                   mismatches={field:sum(field in s["differences"] for s in steps)
                               for field in ("exit","stdout","stderr","db","files","metadata")})
    report = dict(suite="writefile", reference=PIN, subject=digest(cli.read_bytes()), repeats=REPEATS,
                  configuration=dict(platform=sys.platform, locale="C", tz="UTC", umask=f"0o{MASK:03o}",
                                     timestamps="Only explicitly requested file mtime is checked",
                                     metadata="File mode and requested mtime, excluding inode, owner, atime and ctime"),
                  summary=summary, cases=cases)
    print(json.dumps(report,indent=2))
    print(json.dumps(summary), file=sys.stderr)
    return int(summary["passed"] != summary["histories"])


if __name__ == "__main__":
    raise SystemExit(main())
