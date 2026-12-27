"""Point read across rowid and length varint boundaries, both packed and edited.
Pass the pinned oracle, product CLI, window probe and report path.
"""
from pathlib import Path
import hashlib, json, os, subprocess, sys, tempfile
os.environ.update(TZ="UTC",LC_ALL="C")
def sha(data):
    return hashlib.sha256(data).hexdigest()

def run(exe, wd, sql):
    res=subprocess.run([exe,'case.db',sql],cwd=wd,capture_output=True,timeout=10)
    return dict(code=res.returncode,stdout=res.stdout.hex(),stderr=res.stderr.hex(),
                images={x.name:sha(x.read_bytes()) for x in wd.iterdir() if x.is_file()})

def main(ref,cli,probe,output):
    ref,cli,probe=(Path(x).resolve() for x in (ref,cli,probe))
    rows=[]
    for width in (512,1024,2048,4096):
        for size in (6,125,179):
            for base in (1,16102,2096870,268435174,2**48-282,2**56-282,2**63-520):
                with tempfile.TemporaryDirectory() as work:
                    a,b=(Path(work)/name for name in ('ref','bl'))
                    a.mkdir(); b.mkdir()
                    # Fixture made by the oracle. The programs operate in separate
                    # directories. Compare streams and every file after each open.
                    setup=(f"PRAGMA page_size={width}; CREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT,b BLOB);"
                        "WITH RECURSIVE n(i) AS (SELECT 0 UNION ALL SELECT i+1 FROM n WHERE i<518) "
                        f"INSERT INTO t SELECT i+{base},printf('%0{size}d',i),zeroblob(140) FROM n;")
                    seed=run(ref,a,setup)
                    assert seed['code']==0 and not seed['stderr']
                    image=(a/'case.db').read_bytes()
                    assert len(image)>=65536
                    (b/'case.db').write_bytes(image)
                    for stage in range(2):
                        if stage:
                            change=f"DELETE FROM t WHERE k IN ({base+281},{base+283});"
                            # Deliberately test existing edited images independently
                            # of the product's deletion policy.
                            x=run(ref,a,change)
                            assert x['code']==0 and not x['stderr']
                            (b/'case.db').write_bytes((a/'case.db').read_bytes())
                        for delta in (0,127,281,282,518,519):
                            sql=f'SELECT k,s,b FROM t WHERE k={base+delta};'
                            x,y=(run(e,d,sql) for e,d in ((ref,a),(cli,b)))
                            assert x['code']==0 and not x['stderr']
                            p=subprocess.run([probe,'case.db',sql],cwd=b,capture_output=True,timeout=10)
                            head,_,raw=p.stdout.partition(b'\n')
                            direct=head.startswith(b'ok ')
                            assert p.returncode==0 and not p.stderr and (direct or head==b'fallback')
                            if direct:
                                assert raw.hex()==x['stdout']
                            rows.append(dict(width=width,length=size,base=str(base),edited=stage,query=sql,
                                             direct=direct,exact=x==y,expected=x,actual=y))
                        for sql in ("PRAGMA integrity_check;",):
                            x,y=(run(e,d,sql) for e,d in ((ref,a),(cli,b)))
                            assert x['code']==0 and x['stdout']=='6f6b0a' and not x['stderr']
                            rows.append(dict(width=width,length=size,base=str(base),edited=stage,query=sql,
                                             direct=False,exact=x==y,expected=x,actual=y))
    hits=sum(t['direct'] for t in rows)
    passed=sum(t['exact'] for t in rows)
    Path(output).write_text(json.dumps(dict(cli=sha(cli.read_bytes()),oracle=sha(ref.read_bytes()),
                      passed=passed,probes=hits,cases=rows),separators=(',',':'))+'\n')
    print(f"{passed}/{len(rows)} exact opens, {hits} direct probe matches")
    assert passed==len(rows) and hits>0
if __name__=="__main__":
    main(*sys.argv[1:])
