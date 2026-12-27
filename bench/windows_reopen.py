"""Independent Windows large-file timing, separate from the Linux suite."""
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time


def digest(b):
    return hashlib.sha256(b).hexdigest()


def launch(exe, wd, sql, database, flags=()):
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        inp.write((sql + "\n").encode())
        inp.seek(0)
        start = time.perf_counter_ns()
        process = subprocess.Popen([exe,*flags,database], stdin=inp, stdout=out, stderr=err, cwd=wd,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        code = process.wait()
        elapsed = (time.perf_counter_ns()-start)/1000000
        out.seek(0)
        err.seek(0)
        return elapsed, (code,out.read(),err.read())


def main(oracle, current, dest):
    if os.name!="nt":
        raise RuntimeError("Run this timing script on Windows")
    builds = [oracle, current]
    report = dict(platform=platform.platform(), affinity="default", warmups=4, repetitions=20,
                  labels=["SQLite", "BloodLite"], flags=["-newline", chr(30)], sha256=[digest(f.read_bytes()) for f in builds],workloads=[])
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        os.environ.update(TZ="UTC",LC_ALL="C",USERPROFILE=name,HOME=name)
        _, version = launch(oracle,work,"SELECT sqlite_version(),sqlite_source_id();",":memory:")
        report["reference"]=version[1].decode().strip()
        assert version[0]==0 and report["reference"].startswith("3.55.0|2026-12-07 14:18:39 c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985")
        report["candidate"]=subprocess.check_output([current,"--version"],creationflags=subprocess.CREATE_NO_WINDOW).decode().strip()
        seed = "CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);INSERT INTO t VALUES "
        seed += ",".join(f"({k},{k%20},{k*37%1009},'item-{k:06d}')" for k in range(1,100001))+";"
        _, status = launch(oracle,work,seed,"case.db")
        assert status==(0,b"",b""), (status[0],status[2][:100])
        original=(work/"case.db").read_bytes()
        report.update(image=digest(original),bytes=len(original),rows=100000)
        for key,sql in [
            ("point","SELECT label,points FROM t WHERE k=50000;"),
            ("integer aggregates","SELECT sum(points),min(k),max(k) FROM t;"),
            ("grouped","SELECT bucket,count(*),sum(points) FROM t GROUP BY bucket ORDER BY bucket;"),
            ("top 20","SELECT k,points FROM t ORDER BY points DESC,k LIMIT 20;"),
            ("projected text","SELECT label,k,points FROM t ORDER BY points,k DESC LIMIT 50 OFFSET 17;"),
            ("filtered ties","SELECT k,label FROM t WHERE points>=400 ORDER BY bucket DESC,points,k DESC LIMIT 128;")]:
            # Keep raw default output fingerprints, including any CRLF/LF
            # difference. Timed runs use exactly the same record separator.
            defaults=[launch(exe, work, sql, "case.db")[1] for exe in builds]
            assert all(code==0 and not err for code,out,err in defaults)
            assert (work/"case.db").read_bytes()==original
            samples=[[],[]]
            expected=None
            exact=True
            for j in range(-4,20):
                for i in ([0,1] if j%2==0 else [1,0]):
                    ms,result=launch(builds[i],work,sql,"case.db",report["flags"])
                    assert (work/"case.db").read_bytes()==original and len(list(work.glob("case.db*")))==1
                    if expected is None:
                        expected=result
                        assert expected[0]==0 and not expected[2]
                    if result!=expected:
                        print("Mismatch", key, i, result[0],repr(expected[1][:32]),repr(result[1][:32]),repr(result[2][:32]))
                        exact=False
                        break
                    if j>=0:
                        samples[i].append(ms)
                if not exact:
                    break
            row=dict(query=key,sql=sql,exact=exact,stdout=digest(expected[1]),
                     defaults_equal=defaults[0]==defaults[1],
                     defaults=[dict(status=code,out_hex=out.hex(),err_hex=err.hex()) for code,out,err in defaults])
            if exact:
                times=list(map(median,samples))
                row.update(median_ms=times, samples_ms=samples,ratio=times[0]/times[1])
                print(key,*(round(t,4) for t in times),round(row["ratio"],4),flush=True)
            report["workloads"].append(row)
    dest.write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8")
    return int(any(not item["exact"] for item in report["workloads"]))


if __name__=="__main__":
    raise SystemExit(main(*[Path(name).resolve() for name in sys.argv[1:]]))
