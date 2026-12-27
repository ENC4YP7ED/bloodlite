"""Replay scalar and grouped aggregates through independent DB restarts."""
import compare
import reopen_check


def cases():
    reads = (
        "SELECT count(k),count(*),sum(x),count(rowid),min(k),max(k) FROM t",
        "SELECT sum(x+x),count(oid),count(*) FROM t WHERE k>11",
        "SELECT sum(x-x),count(*) FROM t WHERE k<=29",
        "SELECT count(*),sum(x+g),count(k) FROM t WHERE g>1",
        "SELECT sum(g-x),count(*) FROM t",
        "SELECT count(x),sum(k-x),count(*) FROM t WHERE k>-5",
        "SELECT count(*),sum(x+x),count(x) FROM t WHERE k>999999",
        "SELECT count(*),count(k),count(rowid),min(k),max(k) FROM t",
        "SELECT g,count(k),sum(x),min(x),max(x) FROM t GROUP BY g ORDER BY g",
        "SELECT g,sum(x+g),count(*),count(x) FROM t GROUP BY g ORDER BY g DESC",
        "SELECT count(*),sum(a.x+b.x) FROM t a JOIN t b ON a.k=b.k WHERE a.k>9",
        "SELECT sum(a.x-b.g),count(b.k) FROM t a JOIN t b ON a.k=b.k",
        "SELECT count(k),sum(x),min(k) FROM t WHERE x<0",
        "SELECT count(*),sum(x+x) FROM t WHERE k<0",
        "SELECT max(k), count(*) FROM t GROUP BY g ORDER BY g",
    )
    for size in (512,4096,65536):
        for kind,n in (("empty",0),("null",27),("edges",197),("dense",381),("limit",18),("sparse",55)):
            seed=f"PRAGMA page_size={size};CREATE TABLE t(k INTEGER PRIMARY KEY,g INTEGER,x INTEGER,tag TEXT);"
            vals=[]
            for j in range(n):
                g = ("NULL",-32768,-1,0,1,2,7,30,127,128,254,255,256,257,32767,1<<37)[j%16]
                x = ("NULL",-32768,-128,-1,0,1,2,127,128,32767,-400000)[j%11]
                if kind=="dense": g,x=j%255, j*101%28905-11000
                if kind=="limit": x = (1<<62) if j==0 else (-1<<62) if j==1 else 1
                if kind=="null": x="NULL"
                if kind=="sparse":g=j*58941-255
                vals.append(f"({j-8},{g},{x},'v')")
            if n:
                seed+="INSERT INTO t VALUES "+",".join(vals)+";"
            # Each SELECT gets a fresh open and a raw image comparison.
            for j in range(0,len(reads),5):
                yield f"{kind}-{size}-{j}", [compare.Step(seed)] + [
                    compare.Step(s+";") for s in reads[j:j+5]] + [compare.Step("PRAGMA integrity_check;")]


if __name__=="__main__":
    raise SystemExit(reopen_check.main("fold-pages",cases(),"fold-pages.json"))
