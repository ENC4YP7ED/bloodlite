"""Data writes into catalogs with noncanonical child and overflow locations."""
import argparse, itertools, json, tempfile
from pathlib import Path
from deep_catalog import capture, summary

def cases():
    for width,mode in itertools.product((512,1024), ("NONE","FULL","INCREMENTAL")):
        setup=f"PRAGMA page_size={width};PRAGMA auto_vacuum={mode};"
        for displaced in (False,True):
            for count in ((12,13,14,15,28) if width==512 else (26,27,28,29,55)):
                sql = setup+"CREATE TABLE hold(b);"
                if displaced:
                    sql += f"INSERT INTO hold VALUES(zeroblob({width+160}));"
                sql += "".join(f"CREATE TABLE t{i}(x);" for i in range(count))
                sql += "CREATE TABLE fresh(b);"
                name=f"{width}-{mode}-{'interleaved' if displaced else 'empty'}-{count}"
                yield name,sql,[
                    f"INSERT INTO fresh VALUES(zeroblob({width+160}));",
                    "SELECT length(b) FROM fresh;SELECT sum(length(b)) FROM hold;PRAGMA integrity_check;",
                    f"INSERT INTO fresh VALUES(zeroblob({width+160}));"*11,
                    "PRAGMA integrity_check;SELECT rowid,length(b) FROM fresh;"]
        name=f"{width}-{mode}-record"
        sql=setup+f"CREATE TABLE hold(b);INSERT INTO hold VALUES(zeroblob({width+161}));"
        sql+="CREATE TABLE another(a TEXT DEFAULT '"+"Y"*(width+350)+"');"
        yield name,sql,[f"INSERT INTO another VALUES(zeroblob({width*2+56}));","PRAGMA integrity_check;"]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3",type=Path)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("report",type=Path)
    opt=parser.parse_args()
    audit=[]
    with tempfile.TemporaryDirectory() as work:
        a,b=[Path(work)/(x+".db") for x in ("ref","candidate")]
        for case,setup,steps in cases():
            a.unlink(missing_ok=True)
            result=capture(opt.sqlite3.resolve(),a,setup)
            assert result[:3]==(b"",b"",0),(case,result[:3])
            # Both engines begin with an identical on-disk input. Every
            # following command runs in a new process on its own history.
            b.write_bytes(result[3])
            for i,step in enumerate(steps,1):
                ref=capture(opt.sqlite3.resolve(),a,step)
                test=capture(opt.candidate.resolve(),b,step)
                assert not ref[1] and ref[2]==0,(case,i,ref[:3])
                row=dict(case=case,step=i,exact=ref==test,reference=summary(ref),candidate=summary(test))
                if not row['exact']:
                    row["first"]=next((i for i,(l,r) in enumerate(zip(ref[3],test[3] or b"")) if l!=r),None)
                    if i==1:print(case,ref[:3]==test[:3],row["first"],test[1][:80])
                audit.append(row)
    opt.report.write_text(json.dumps(audit,indent=2)+"\n")
    n=sum(row["exact"] for row in audit)
    print(f"{n}/{len(audit)} exact steps")
    raise SystemExit(n!=len(audit))

if __name__=="__main__":
    main()

