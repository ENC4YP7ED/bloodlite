"""Check stored aggregate declarations against dynamic values and a replaced table."""
import exec_compare

def histories():
    for decl in ("INTEGER","int","REAL","FLOAT","double precision","BLOB","TEXT","NUMERIC","", "FLOATING POINT"):
        create="xCREATE TABLE t(k INTEGER PRIMARY KEY, v "+decl+")"
        for query in ("sum(v)", "min(v)", "max(v)", "count(v)"):
            for name,initial in (
                ("one","(1,9)"),("signed","(-5,-1),(7,0),(13,42)"),
                ("null","(1,NULL),(2,NULL)"),("mixed","(1,3),(2,2.25),(3,NULL)"),
                ("numeric-string","(1,'17'),(2,'3')"),("hi","(1,9223372036854775807),(2,-21)"),
            ):
                rows="xINSERT INTO t VALUES "+initial
                prepare="pSELECT "+query+" FROM t"
                start=[create,rows,prepare,"s","s","r","s","s","r"]
                for change,cmds in (
                    ("restart",["xINSERT INTO t VALUES (88,-2)"]),
                    ("schema",["xDROP TABLE t","xCREATE TABLE t(k INTEGER PRIMARY KEY,v REAL)","xINSERT INTO t VALUES(1,7),(2,9)"]),
                    ("rollback",["xBEGIN","xDELETE FROM t","xROLLBACK"]),
                ):
                    yield decl+"-"+query+"-"+name+"-"+change,start+cmds+["s","s","r","s","s","f","@"]

if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
