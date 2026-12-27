#!/usr/bin/env python3
"""Compare .once and .output in isolated directories with new destinations."""
from pathlib import Path
import tempfile,sys,json
from open_gaps import execute,info

def cases():
    seed="CREATE TABLE t(k,v);INSERT INTO t VALUES(2,'blue'),(3,NULL),(5,'中文');"
    close="SELECT k FROM t ORDER BY k; PRAGMA integrity_check;"
    for mode in ['list','json','box','quote','csv','insert','tabs','column']:
        for target in ['once','output']:
            for head in ['on','off']:
                for n,q in enumerate([
                    'select * from t;\nselect 7;',
                    'select 1; select 2;\nselect 3;',
                    'select 1;   -- hello\nselect 2;',
                    'select 1;\n.headers off\nselect 2;',
                    'select *\nfrom t\nwhere k=5;\nselect 7;',
                    '.schema t\nselect 4;',
                    'select 4;\n.output\nselect 5;',
                    'select 4;\n.once next.txt\nselect 5;\nselect 6;',
                    'update t set v=upper(v);\nselect 9;',
                    'select bad;\nselect 1;',
                    'select 1 where 0;\nselect 2;',
                    '-- text\n\nselect 1;\nselect 2;',
                    'select hex(zeroblob(600));\nselect 3;',
                    'select 5;\n.output other.txt\nselect 6;\nselect 7;\n.output stdout\nselect 8;',
                    '.mode box\nselect * from t;',
                    ''
                ]):
                    yield f'{mode}-{target}-{head}-{n}',[seed,f'.mode {mode}\n.headers {head}\nselect 0;\n.{target} "new file.txt"\n'+q,close]

def main():
    a,b=map(lambda p:str(Path(p).resolve()),sys.argv[1:3])
    reports=[]
    for label,steps in cases():
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            report={"name":label,"steps":steps,"differences":[]}
            for i,sql in enumerate(steps):
                left=execute(a,Path(l),sql);right=execute(b,Path(r),sql)
                if left==right:continue
                for field in sorted(set(left)|set(right)):
                    x,y=left.get(field),right.get(field)
                    if x==y:continue
                    offset=next((k for k,(u,v) in enumerate(zip(x or b"",y or b"")) if u!=v),min(len(x or b""),len(y or b"")))
                    report["differences"].append(dict(step=i,field=field,first_byte=offset,expected=info(x),actual=info(y)))
            reports.append(report)
            if report["differences"]: print(label,",".join(sorted(set(x["field"] for x in report["differences"]))) or "match")
    matched=sum(not r["differences"] for r in reports)
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports),passed=matched,cases=reports),indent=2)+"\n")
    print(f"{matched}/{len(reports)} match")
    return int(matched!=len(reports))
if __name__=="__main__":raise SystemExit(main())
