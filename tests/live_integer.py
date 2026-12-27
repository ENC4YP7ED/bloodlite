"""Exercise live integer folds across rowid widths, storage changes and resets."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT, v INTEGER, extra BLOB)"
    limits = [-2**63 + 1, -128, -1, 0, 1, 127, 128, 16383, 16384, 2**21, 2**28,
              2**35, 2**42, 2**49, 2**56, 2**63 - 2]
    values = ["-128", "-129", "127", "128", "32768", "-32769", "8388608", "-8388609",
              "2147483648", "-2147483649", "140737488355328", "-140737488355329", "0", "1",
              "NULL", "-7"]
    cases = [
        ("widths", list(zip(limits, values))),
        ("prefix", [(1, "NULL"), (2, "NULL")]),
        ("all-values", [(1, "7"), (2, "-128"), (3, "0"), (4, "1")]),
        ("overflow", [(1, "9223372036854775807"), (2, "1"), (3, "-1")]),
        ("underflow", [(1, "-9223372036854775807"), (2, "-2"), (3, "5")]),
        ("mixed", [(1, "NULL"), (2, "'text'"), (3, "2.5"), (4, "-32769")]),
        ("split", [(3 * i - 250, values[i % len(values)]) for i in range(510)]),
    ]
    for label, rows in cases:
        cells = [f"({k},'{'x' * (i % 19)}',{v},NULL)" for i, (k, v) in enumerate(rows)]
        put = "xINSERT INTO t VALUES " + ",".join(cells)
        for column in ("k", "v"):
            for fn in ("sum", "min", "max", "count"):
                read = f"pSELECT {fn}({column}) FROM t"
                trace = ["s", "s", "r", "s", "s", "r"]
                for mode in ("original", "rollback"):
                    start = [create, "xBEGIN", put, "xCOMMIT", read] + trace
                    if mode == "rollback":
                        start += ["xBEGIN", "xDELETE FROM t", "xROLLBACK"] + trace
                    yield f"{label}-{column}-{fn}-{mode}", start + ["f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
