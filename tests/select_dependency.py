"""Retained SELECT dependencies, aliases and main/temp resolution via the native ABI."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY, score INTEGER)"
    add = "xINSERT INTO t VALUES (1,7)"
    reset = ["s", "s", "r"]
    replace = ["xDROP TABLE t", create, "xINSERT INTO t VALUES (1,19)"]
    create_temp = ["xCREATE TEMP TABLE t(k INTEGER PRIMARY KEY, score INTEGER)",
                   "xINSERT INTO temp.t VALUES (1,57)"]
    for shape, query in (
        ("simple", "score FROM t"),
        ("predicate", "score FROM t WHERE score>0"),
        ("empty", "score FROM t WHERE score<0"),
        ("alias", "a.score AS pick FROM t AS a WHERE a.k=1"),
        ("implicit", "a.score FROM t a"),
        ("qualified", "score FROM main.t"),
        ("quoted", "[score] FROM [main].[t] AS [q]"),
        ("order", "score FROM t ORDER BY k LIMIT 1"),
        ("filtered", "sum(score) AS total FROM t WHERE k>0"),
        ("aggregate", "max(score) FROM t"),
        ("lookup", "score FROM t WHERE k=?1"),
        ("parameter", "score+?1 FROM t"),
        ("nested", "(SELECT score FROM t)"),
        ("constant", "1 AS x"),
        ("literal", "'FROM t WHERE x'= 'FROM t WHERE x'"),
    ):
        for prime, before in (("ready", []), ("used", reset), ("interrupted", ["s", "r"])):
            start = [create, add, "pSELECT " + query] + (["b1"] if "?1" in query else []) + before
            for label, change in (
                ("data", ["xUPDATE t SET score=22"]),
                ("replace", replace),
                ("sibling", ["xCREATE TABLE sibling(x)"]),
                ("rollback", ["xBEGIN", "xCREATE TABLE sibling(x)", "xROLLBACK"]),
                ("index", ["xCREATE INDEX ix ON t(score)"]),
                ("manual", ["xPRAGMA schema_version=39"]),
                ("repeat", replace + reset + ["xCREATE TABLE sibling(x)"] + reset + replace),
                ("temp", create_temp + reset + ["xDROP TABLE temp.t"]),
                ("temp_other", ["xCREATE TEMP TABLE other(x)", "xCREATE TABLE z(k)"]),
            ):
                yield f"{shape}-{prime}-{label}", start + change + reset + ["s", "s", "f", "@"]
    for shape, query in (
        ("unqualified", "score FROM t"),
        ("explicit", "score FROM temp.t"),
        ("main", "score FROM main.t"),
        ("filter", "score FROM t WHERE k=1"),
        ("alias", "q.score FROM temp.t AS q"),
        ("constant", "42"),
    ):
        start = [create, add] + create_temp + ["pSELECT " + query] + reset
        for label, change in (
            ("main_schema", ["xCREATE TABLE z(v)"]),
            ("main_data", ["xUPDATE main.t SET score=45"]),
            ("temp_data", ["xUPDATE temp.t SET score=92"]),
            ("replace", ["xDROP TABLE temp.t"] + create_temp),
            ("other", ["xCREATE TEMP TABLE y(x)"]),
            ("drop", ["xDROP TABLE temp.t"]),
        ):
            if label=="drop" and shape in ("explicit", "alias"):
                continue
            yield f"shadow-{shape}-{label}", start + change + reset + ["s", "s", "f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
