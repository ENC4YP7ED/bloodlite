import exec_compare

def histories():
    create="xCREATE TABLE t(k INTEGER PRIMARY KEY,s TEXT,v INT)"
    show=["pSELECT * FROM t ORDER BY k","s","s","f","@"]
    def batch(a,b):
        return "xINSERT INTO t VALUES "+",".join(f"({k},'ö;{k}',{(k*37)%12000-350})" for k in range(a,b))
    for n in (3,333):
        ins=batch(1,n)
        more=batch(n,n+4)
        for tag,sequence in (
          ("add-column",["xALTER TABLE t ADD COLUMN x INTEGER DEFAULT 42",more,"xINSERT INTO t VALUES(1123,'α',4,5),(1324,'β',6,7)"]),
          ("rename-column",["xALTER TABLE t RENAME COLUMN v TO points",more]),
          ("rename-table",["xALTER TABLE t RENAME TO r",more,"xALTER TABLE r RENAME TO t",more]),
          ("indexed",["xCREATE INDEX ix ON t(v)",more]),
          ("trigger",["xCREATE TRIGGER ins AFTER INSERT ON t BEGIN UPDATE t SET v=42 WHERE k=NEW.k; END",more]),
          ("recreate",["xDROP TABLE t",create,more]),
          ("query-only",["xPRAGMA query_only=ON",more,"xPRAGMA query_only=off",more]),
          ("rollback-ddl",["xSAVEPOINT s","xALTER TABLE t ADD COLUMN x INT","xROLLBACK TO s","xRELEASE s",more]),
        ):
            yield f"{tag}-{n}",[create,"xBEGIN",ins]+sequence+["xCOMMIT"]+show
        yield f"prepped-{n}",[create,"pALTER TABLE t RENAME COLUMN v TO points","xBEGIN",ins,"s","f",more,"xCOMMIT"]+show
        yield f"prepped-reader-{n}",[create,"pSELECT v FROM t WHERE k=?1","b1","xBEGIN",ins,"s","r","xROLLBACK","s","f"]+show
    for count in (1,2,4,8,9,24,62,63,64,126,127,128):
        names=",".join(f"a{i} INT"for i in range(count))
        rows=",".join("("+",".join(str((i+j)%3) for i in range(count))+")" for j in range(7))
        yield f"wide-{count}",[f"xCREATE TABLE t({names})","xBEGIN","xINSERT INTO t VALUES "+rows,"xEND","@","pSELECT sum(a0) FROM t","s","s","f"]
    for first in (-999999999999999999,-128,-1,125,16382,2147483648,140737488355327,999999999999999900):
        yield f"key-{first}",[create,"xBEGIN",batch(first,first+18),"xEND","@","pSELECT max(k) FROM t","s","s","f"]+show
    for mode in ("ON","OFF","FAST"):
        yield f'secure-{mode}',[create,f"xPRAGMA secure_delete={mode}","xBEGIN",batch(1,1111),"xEND","@"]+show

exec_compare.histories=histories
raise SystemExit(exec_compare.main())
