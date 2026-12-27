"""Live aggregate resets and one-leaf key lookups via the public adapter."""
import exec_compare


def histories():
    for width in (512,4096,65536):
        setup=[f"xPRAGMA page_size={width}",
               "xCREATE TABLE t(id INTEGER PRIMARY KEY, score INT, note TEXT)"]
        for query in ("min(id)", "max(id)", "count(id)", "sum(id)",
                      "sum(score)", "count(score)", "min(score)", "count(*)"):
            prep=f"pSELECT {query} FROM t"
            start=setup+["xINSERT INTO t VALUES (1,42,'a'),(2,-7,'b')", prep]
            for label, change in (
                ("append", ["xINSERT INTO t VALUES (3,6,'c')"]),
                ("number", ["xINSERT INTO t VALUES (3,2.5,'c')"]),
                ("schema", ["xCREATE TABLE u(x)"]),
                ("empty", ["xDELETE FROM t"]),
                ("rename", ["xALTER TABLE t RENAME COLUMN note TO label"]),
                ("rollback", ["xBEGIN", "xINSERT INTO t VALUES (3,6,'c')", "xROLLBACK"]),
                ("error", ["xINSERT INTO t VALUES (1,10,'repeat')"]),
            ):
                yield f"{width}-{query}-{label}", start+["s","s","r"]+change+[
                    "s","s","r","s","s","f","@"]
        for label, keys in (
            ("dense", list(range(124,133))),
            ("negative", list(range(-19,-8))),
            ("cross", list(range(-3,4))),
            ("gaps", [-200,3,7,20]),
            ("split", list(range(1,151))),
        ):
            put=["pINSERT INTO t VALUES(?1,?1,?2)"]
            for key in keys:
                put.extend([f"b{key}", "s", "r"])
            literal="xINSERT INTO t VALUES "+",".join(f"({k},{-k},'v')" for k in keys)
            for mode, data in (("prepare",put+["f"]), ("literal",[literal])):
                for col in ("id","score","note"):
                    commands=setup+data+[f"pSELECT {col} FROM t WHERE id=?1"]
                    for key in [keys[0]-1,keys[0],keys[len(keys)//2],keys[-1],keys[-1]+1]:
                        commands.extend([f"b{key}", "s"])
                        if key in keys: commands.append("s")
                        commands.append("r")
                    yield f"{width}-{label}-{mode}-{col}", commands+["f","@"]


if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
