"""Replay WITHOUT ROWID leaf and divider changes from the same closed file."""
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile


def run(exe, folder, sql):
    proc = subprocess.run([exe, "case.db", sql], cwd=folder, capture_output=True, timeout=10)
    files = {path.name: path.read_bytes() for path in folder.iterdir()}
    return dict(code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr, files=files)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def summary(results):
    return dict(code=results["code"], stdout=digest(results["stdout"]), stderr=digest(results["stderr"]),
                files={k: digest(v) for k, v in results["files"].items()})


def cases():
    for width, n in [(512, 48), (1024, 95)]:
        for layout, columns in [
            ("primary", "k INTEGER PRIMARY KEY,s TEXT,v INTEGER"),
            ("descending", "k INTEGER PRIMARY KEY DESC,s TEXT,v INTEGER"),
            ("compound", "k INTEGER,s TEXT,v INTEGER,PRIMARY KEY(s COLLATE NOCASE,k DESC)"),
            ("secondary", "k INTEGER PRIMARY KEY,s TEXT,v INTEGER"),
        ]:
            keys = list(range(1, n+1))
            random.Random(width+3).shuffle(keys)
            vals = ",".join(f"({k},'c{k:04d}',{k%100})" for k in keys)
            extra = "CREATE INDEX ix ON t(s);" if layout == "secondary" else ""
            seed = (f"PRAGMA page_size={width};CREATE TABLE t({columns}) WITHOUT ROWID;"
                    f"{extra}INSERT INTO t VALUES{vals};")
            for mode in ("OFF", "ON", "FAST"):
                prefix = f"{width}-{layout}-{mode}"
                exhaustive = layout == "primary" and mode == "OFF"
                for key in (keys if exhaustive else [1, 2, 8, 16, n//2, n-1, n]):
                    yield prefix+f"-del-{key}", seed, mode, f"DELETE FROM t WHERE k={key};"
                    if exhaustive:
                        yield prefix+f"-grow-{key}", seed, mode, f"UPDATE t SET s='old-abcdefghijkl' WHERE k={key};"
                        if key != 16:
                            yield prefix+f"-equal-{key}", seed, mode, f"UPDATE t SET v=44 WHERE k={key};"
                if layout == "primary":
                    for tail, statement in [
                        ("gap", "INSERT INTO t VALUES(123,'u',4),(119,'v',5),(120,'w',7);"),
                        ("multidel", "DELETE FROM t WHERE k IN(2,7,10);"),
                        ("many", "UPDATE t SET v=v+1;"),
                        ("key", "UPDATE t SET k=k+1000 WHERE k=3;"),
                        ("swap", "DELETE FROM t WHERE k=2;INSERT INTO t VALUES(6+200,'other',5);"),
                    ]:
                        yield prefix+"-"+tail, seed, mode, statement
                for tail, statement in [
                    ("append", f"INSERT INTO t VALUES({n+1},'x',2);"),
                    ("prepend", "INSERT INTO t VALUES(-1,'a',1);"),
                    ("change", "UPDATE t SET v=44 WHERE k=16;"),
                    ("resize", "UPDATE t SET s='old-16' WHERE k=16;"),
                    ("cycle", "DELETE FROM t WHERE k=16;INSERT INTO t VALUES(16,'c0016',5);"),
                    ("rollback", "BEGIN;DELETE FROM t WHERE k=16;ROLLBACK;"),
                ]:
                    yield prefix+"-"+tail, seed, mode, statement


def main():
    ref, bl, report = [Path(p).resolve() for p in sys.argv[1:]]
    os.environ.update(TZ="UTC", LC_ALL="C", LANG="C")
    identity = subprocess.check_output([ref, ":memory:", "SELECT sqlite_version(),sqlite_source_id()"])
    if not identity.startswith(b"3.55.0|"):
        raise ValueError("Expected SQLite 3.55.0")
    result = dict(oracle=identity.decode(), candidate=digest(bl.read_bytes()), cases=[], passed=0)
    seeds = {}
    check = "PRAGMA integrity_check;SELECT k,s,v FROM t ORDER BY k;"
    for name, setup, mode, sql in cases():
        if setup not in seeds:
            with tempfile.TemporaryDirectory() as work:
                source = run(ref, Path(work), setup)
                assert source["code"] == 0 and not source["stderr"] and list(source["files"]) == ["case.db"]
                seeds[setup] = source["files"]["case.db"]
        seed = seeds[setup]
        steps = []
        for exe in (ref, bl):
            with tempfile.TemporaryDirectory() as work:
                root = Path(work)
                (root/"case.db").write_bytes(seed)
                first = run(exe, root, f"PRAGMA secure_delete={mode};" + sql)
                second = run(exe, root, check)
                own = run(ref, root, check)
                steps.append([first, second, own])
        assert all(r["code"] == 0 and not r["stderr"] for r in steps[0])
        assert steps[0][1]["stdout"].startswith(b"ok\n")
        ok = steps[0] == steps[1]
        entry = dict(name=name, seed=digest(seed), steps=[summary(v) for v in steps[0]], passed=ok)
        if ok:
            result["passed"] += 1
        else:
            entry["actual"] = [summary(v) for v in steps[1]]
            a, b = [v[0]["files"]["case.db"] for v in steps]
            entry["first_byte"] = next((i for i, (x, y) in enumerate(zip(a, b)) if x!=y),
                                       min(len(a),len(b)) if a!=b else None)
            entry["integrity"] = steps[1][-1]["stdout"][:72].decode(errors="replace")
        result["cases"].append(entry)
    report.write_text(json.dumps(result, indent=2)+"\n")
    print(f"{result['passed']}/{len(result['cases'])} exact WITHOUT ROWID edit histories")
    return int(result["passed"] != len(result["cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
