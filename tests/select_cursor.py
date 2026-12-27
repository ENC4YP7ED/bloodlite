"""Step a retained cursor across DDL, partial reads, failed prepares and data-only controls."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY,n INTEGER)"
    rows = "xINSERT INTO t VALUES (1,-4),(2,8),(3,7)"
    before = [create, rows]
    for label,sql in (
        ("many", "SELECT k,n FROM t ORDER BY k"),
        ("sparse", "SELECT n FROM t WHERE k>1 ORDER BY k"),
        ("limit", "SELECT n FROM t ORDER BY n LIMIT 2"),
        ("filtered", "SELECT sum(n) FROM t WHERE n>0"),
        ("bound", "SELECT n FROM t WHERE k=?1"),
        ("zero", "SELECT k FROM t WHERE 0"),
        ("constant", "SELECT 12"),
    ):
        for prime,reads in (("ready", []), ("step", ["s","r"]), ("drain", ["s","s","s","s","r"])):
            start=before+["p"+sql]+(["b2"] if "?1" in sql else [])+reads
            for event, commands in (
                ("drop", ["xDROP TABLE t",create,rows]),
                ("data", ["xDELETE FROM t",rows]),
                ("create", ["xCREATE TABLE u(x)"]),
                ("drop-index", ["xCREATE INDEX ix ON t(n)", "s","r","xDROP INDEX ix"]),
                ("same", ["xCREATE TABLE IF NOT EXISTS t(x)"]),
            ):
                yield f"{label}-{prime}-{event}", start+commands+["s","s","s","s","r","s","f","@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
