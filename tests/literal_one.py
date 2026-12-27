"""Direct single tuple append, then close, redo, roll back or read it."""
import exec_compare


def histories():
    for width in (512,4096,65536):
        init=[f"xPRAGMA page_size={width}","xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT NOT NULL,n INT)"]
        lookup=["pSELECT k,s,n FROM t ORDER BY k","s","s","s","f","@"]
        for k in (-140737488355329,-1,0,1,127,128,16384,72057594037927936):
            for value in ("'A'","'é;🍎'","'"+"q"*57+"'","'x''y'"):
                base=f"xINSERT INTO t VALUES({k},{value},-32769)"
                for name,seq in (
                    ("bare",[base,"@"]),
                    ("after",["xBEGIN",base,"xCOMMIT","@",base]),
                    ("rollback",["xBEGIN",base,"xROLLBACK","@",base]),
                    ("read",["xBEGIN",base,"pSELECT n FROM t WHERE k=?1",f"b{k}","s","f","xROLLBACK"]),
                    ("savepoint",["xSAVEPOINT s",base,"xROLLBACK TO s","xRELEASE s"]),
                    ("tail",[base+" garbage","@",base+"; SELECT total_changes(),changes();"]),
                ):
                    yield f"{width}-{k}-{len(value)}-{name}",init+seq+lookup
        for n in (6,8,58,66,100):
            for cap in (2,4,10):
                setup=init+[f"xPRAGMA max_page_count={cap}","xBEGIN"]
                rows=[f"xINSERT INTO t VALUES({j},'{'x'*49}',{j})" for j in range(1,n+1)]
                yield f"full-{width}-{cap}-{n}", setup + rows + ["xCOMMIT"] + lookup


if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
