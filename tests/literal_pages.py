"""Cross-check literal INSERT page staging, rollback and deferred reads."""
import exec_compare


def histories():
    create="xCREATE TABLE t(id INTEGER PRIMARY KEY, s TEXT NOT NULL, v INT)"
    show=["pSELECT id,s,v FROM t ORDER BY id","s","s","f","@"]
    def batch(ids):
        return "xINSERT INTO t VALUES "+",".join(f"({k},'ö;{k}',{(k*37)%12000-350})" for k in ids)
    def query(sql):
        return ["p"+sql,"s","s","f"]
    def fetch(k):
        return ["pSELECT v FROM t WHERE id=?1",f"b{k}","s","s","f"]
    for width in (512,4096,65536):
        for size in (1,2,180,557):
            start=[f"xPRAGMA page_size={width}",create]
            ins=batch(range(1,size+1))
            checks=fetch(size)+fetch(size+1)+query("SELECT sum(v) FROM t")+query("SELECT max(id) FROM t")
            for tag,suffix in (
                ("commit",[ins,"xCOMMIT"]+checks),
                ("rollback",[ins,"xROLLBACK"]),
                ("readback",[ins]+checks+["@","xROLLBACK"]),
                ("savepoint",[ins,"xSAVEPOINT s",batch(range(size+1,size+7)),"xROLLBACK TO s","xRELEASE s","xEND"]),
                ("holes",[batch(range(-size,size,2))]+checks+["xCOMMIT"]),
                ("duplicate",[ins+",(1,'late',1)","@","xCOMMIT"]),
                ("arity",[ins+",(3000,'missing')","@","xROLLBACK"]),
                ("coercion",[ins+",(3000,123,'55')","xCOMMIT"]),
                ("escaped",[ins+",(3000,'it''s',55)","xCOMMIT"]),
                ("null",[ins+",(3000,NULL,5)","@","xEND"]),
                ("trailing",[ins+"; SELECT 1;","xEND"]),
                ("retained",[ins,"pSELECT id FROM t WHERE id=?1","b1","s","r","xROLLBACK","s","f"]),
                ("second-tx",[ins,"xCOMMIT","xBEGIN",batch(range(size+1,size+310)),"xROLLBACK"]+checks),
            ):
                yield f"{tag}-{width}-{size}",start+["xBEGIN"]+suffix+show
    values=(-140737488355329,-2147483649,-8388609,-32769,-129,-128,-1,0,1,2,127,128,32768,8388608,2147483648,140737488355328)
    for n in (0,1,57,58):
        text="a"*n
        cmd="xINSERT INTO t VALUES "+",".join(f"({i},'{text}',{v})" for i,v in enumerate(values,1))
        yield f"width-{n}",[create,"xBEGIN",cmd,"xCOMMIT"]+fetch(3)+query("SELECT sum(v) FROM t")+show
    yield "auto-key",["xCREATE TABLE t(s TEXT,v INTEGER)","xBEGIN","xINSERT INTO t VALUES('a',12),('b',14)","xCOMMIT"]+query("SELECT rowid,s,v FROM t")+["@"]
    yield "other-order",["xCREATE TABLE t(s TEXT,id INTEGER PRIMARY KEY,v INTEGER)","xBEGIN","xINSERT INTO t VALUES('a',4,11),('b',5,15)","xCOMMIT"]+fetch(5)+show
    yield "overflow",[create,"xBEGIN","xINSERT INTO t VALUES "+",".join(f"({i},'v',999999999999999999)" for i in range(1,13)),"xCOMMIT"]+query("SELECT sum(v) FROM t")+show
    for width in (512,4096):
        for cap in (2,3,4,5):
            setup=[f"xPRAGMA page_size={width}",create,f"xPRAGMA max_page_count={cap}"]
            for prefix in ([],["xBEGIN"],["xSAVEPOINT a"]):
                for prior in (0,5):
                    start=setup+prefix+([batch(range(1,prior+1))] if prior else [])
                    full=batch(range(prior+1,1101))
                    end=["xCOMMIT"] if prefix else []
                    yield f"limit-{width}-{cap}-{prefix}-{prior}",start+[full,"@"]+end+show
            yield f"limit-syntax-{width}-{cap}",setup+["xBEGIN",batch(range(1,1101))+",(1,2,)","xROLLBACK"]+show


if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
