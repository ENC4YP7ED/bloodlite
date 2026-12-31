"""Exercise ordinary SQL for compiler profiling. No timing workloads are used."""
from pathlib import Path
import itertools, shutil, tempfile, subprocess, sys
app = Path(sys.argv[1]).resolve()
profiles = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
# Keep the fixture path independent of the build output directory. Mounted
# databases resolve their absolute paths, including during training.
with tempfile.TemporaryDirectory() as work:
    sequence = itertools.count()
    env = None
    if profiles is not None:
        # Blood scans its environment during startup. Avoid profiling the
        # caller's variables and path lengths, and keep each launch separate.
        env = dict(LC_ALL="C", TZ="UTC", LLVM_PROFILE_FILE="run.profraw")

    def run(statement,db="scratch.db",flags=(),arg=False):
        args=[app,*flags,db]
        if arg: args.append(statement)
        p=subprocess.run(args,cwd=work,env=env,input=None if arg else statement.encode(),capture_output=True,timeout=60)
        if p.returncode or p.stderr:
            raise RuntimeError((statement[:80],p.returncode,p.stderr[:220]))
        if profiles is not None:
            trace = Path(work) / "run.profraw"
            if not trace.stat().st_size:
                raise RuntimeError("Empty training trace")
            shutil.move(trace, profiles / f"raw-{next(sequence):04d}.profraw")

    run("SELECT 'Ready', 37, NULL;",":memory:")
    run("SELECT (3+7)*2, abs(-8), upper('cafe');",":memory:",arg=True)
    run("PRAGMA page_size=2048; CREATE TABLE items(code INTEGER PRIMARY KEY, label TEXT, cost INT, qty INTEGER);")
    for start in range(0,250,50):
        vals=','.join(f"({k},'f{k}',{k%31-15},{k%9+1})" for k in range(start+1,start+51))
        run(f"BEGIN; INSERT INTO items VALUES {vals}; COMMIT;")
    for k in [47, 21, 233]:
        run(f"SELECT label,qty FROM items WHERE code={k};",arg=True)
    run("SELECT code,cost FROM items WHERE cost>3 ORDER BY cost DESC,code LIMIT 14;")
    run("SELECT qty, count(*), sum(cost) FROM items GROUP BY qty;")
    run("SELECT min(code), max(code), sum(qty), count(*) FROM items;")
    run("SELECT code FROM items WHERE code BETWEEN 31 AND 49;", flags=("-csv","-header"))
    run("SELECT label, cost FROM items WHERE code<15;",flags=("-json",))
    run("BEGIN; UPDATE items SET cost=cost-2 WHERE code IN(8,24,52); ROLLBACK;")
    run("CREATE TABLE notes(n INTEGER PRIMARY KEY, i INTEGER); INSERT INTO notes VALUES(8,72),(10,95),(12,23);")
    run("SELECT n,label FROM items JOIN notes ON i=code WHERE cost<10;")
    run("CREATE INDEX item_price ON items(cost);")
    run("UPDATE items SET label='planned' WHERE code=7;")
    run("DELETE FROM notes WHERE n<10;")
    run("PRAGMA integrity_check;")
    run(".tables\n.schema items\nSELECT count(*) FROM items;\n")
    for size in (512,4096):
        keys=list(range(1,88))
        for order in (keys[::-1],keys[3::4]+keys[1::4]+keys[2::4]+keys[::4]):
            values=','.join(f"({k},'n{k}')" for k in order)
            run(f"PRAGMA page_size={size}; CREATE TABLE q(k INTEGER PRIMARY KEY,b TEXT); BEGIN; INSERT INTO q VALUES {values}; COMMIT; SELECT count(*) FROM q;",":memory:")
    run("DROP TABLE notes;")
    # Cover larger files, multiple plans per session and text with varied widths.
    for batch in range(9):
        vals=','.join(f"({k},'unit {k}',{(k*7)%211-97},{k%8+1})" for k in range(251+batch*417,668+batch*417))
        run(f"BEGIN; INSERT INTO items VALUES {vals}; COMMIT;")
    run("SELECT qty, count(*),sum(cost) FROM items WHERE qty>=2 GROUP BY qty;")
    run("SELECT label FROM items WHERE code=2149;")
    run("BEGIN; UPDATE items SET qty=qty+2 WHERE code BETWEEN 399 AND 426; ROLLBACK;")
    run("SELECT cost,label FROM items ORDER BY cost DESC,code ASC LIMIT 17;")
    run("SELECT sum(cost) FROM items; SELECT min(qty) FROM items; SELECT max(code) FROM items;")
    run("PRAGMA integrity_check;")
    print("Profile input completed")
