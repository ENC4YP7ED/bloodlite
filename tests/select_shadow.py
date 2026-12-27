"""Check SELECT re-resolution when temporary objects appear or disappear between steps."""
import exec_compare


def histories():
    create = ["xCREATE TABLE t(k INTEGER PRIMARY KEY, score INTEGER)",
              "xINSERT INTO t VALUES(1,7)"]
    temp = ["xCREATE TEMP TABLE t(k INTEGER PRIMARY KEY, score INTEGER)",
            "xINSERT INTO temp.t VALUES(1,9)"]
    drop = ["xDROP TABLE temp.t"]
    read = ["s", "s", "r"]
    finish = ["s", "s", "f", "@"]
    for label, expr in (
        ("simple", "score FROM t"),
        ("predicate", "score FROM t WHERE score>0"),
        ("lookup", "score FROM t WHERE k=?1"),
        ("qualified", "score FROM main.t"),
        ("alias", "a.score AS col FROM t AS a"),
        ("aggregate", "sum(score) FROM t"),
        ("alias_aggregate", "sum(score) AS total FROM t"),
        ("constant", "1 AS [FROM]"),
        ("comparison", "NULL IS DISTINCT FROM 't'"),
    ):
        query = ["pSELECT "+expr] + (["b1"] if "?1" in expr else [])
        for prime, prior in (("ready", []), ("used", read)):
            for mode, before, change in (
                ("other", ["xCREATE TEMP TABLE z(y)"], ["xCREATE TABLE sibling(x)"]),
                ("masked", [], temp + read + ["xCREATE TABLE sibling(x)"]),
                ("reveal", temp, drop + read + ["xCREATE TABLE sibling(x)"]),
                ("cycle", [], temp + read + drop + read + ["xCREATE TABLE sibling(x)"]),
                ("unrelated", [], ["xCREATE TEMP TABLE z(y)"] + read + ["xCREATE TABLE sibling(x)"]),
                ("change", temp, ["xUPDATE temp.t SET score=8"] + read + ["xDELETE FROM main.t"]),
            ):
                yield f"{label}-{prime}-{mode}", create + before + query + prior + change + read + finish


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
