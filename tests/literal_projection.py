#!/usr/bin/env python3
"""Check column-free projections, headers and fallback scripts with persisted images."""
import itertools, json,subprocess,sys,tempfile
from pathlib import Path
from narrow_read import cli

def cases():
    atoms=["007","0","999999999999999999","'a''b'","'Ångström'","'a,b'","''","NULL","True","fAlSe"]
    for i,a in enumerate(atoms):
        yield f"SELECT {a};"
        yield f"SeLeCt {a}, {atoms[i-1]}, {atoms[i-2]}; SELECT {atoms[i-3]};"
    for x in ["0x7f", "1_000", "1+2", "1.2", "123e-2", "1 as v", "1 FROM t", "1 LIMIT 0", "1 WHERE 0", "-2", "NULL,","'x' as s","x'4142'", "'a; b', 2", "NULL, /*a*/ 1", "1 UNION ALL SELECT 1", "1, 2 ORDER BY 1", "1, 2 FROM no_such"]:
        yield f"SELECT {x};"
def main():
    a,b=[str(Path(f).resolve()) for f in sys.argv[1:3]]
    flags=[[],["-header","-csv"],["-json"],["-quote"],["-header","-column"],["-separator","<>"]]
    report=[]
    for i,(sql,opts) in enumerate(itertools.product(cases(),flags)):
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            x,y=[cli(engine,Path(root),"CREATE TABLE t(x); INSERT INTO t VALUES(5); "+sql,opts,i%3!=0) for root,engine in [(l,a),(r,b)]]
            keys=[k for k in x if x[k]!=y[k]]
            report.append(dict(sql=sql,flags=opts,differences=keys))
            if keys:print(sql,opts,keys,repr(x[keys[0]])[:80],repr(y[keys[0]])[:80])
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+"\n")
    n=sum(not w['differences'] for w in report)
    print(f"{n}/{len(report)} exact literal projection scripts")
    return int(n!=len(report))
if __name__=="__main__": raise SystemExit(main())
