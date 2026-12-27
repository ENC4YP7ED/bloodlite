"""Retain ordinary and table-independent SELECT statements across a schema change."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY, score INTEGER)"
    initial = [create, "xINSERT INTO t VALUES(1,7)"]
    for label, sql in (
        ("plain", "SELECT score FROM t"),
        ("expression", "SELECT score + 1 AS adjusted FROM t"),
        ("qualified", "SELECT t.k,t.score FROM t"),
        ("constant", "SELECT 42 AS answer"),
    ):
        for prior, reads in (("ready", []), ("reset", ["s", "s", "r"])):
            for mode, change in (
                ("data", ["xDELETE FROM t"]),
                ("schema", ["xDROP TABLE t", create]),
            ):
                yield f"{label}-{prior}-{mode}", initial + ["p"+sql] + reads + change + [
                    "xINSERT INTO t VALUES(3,19)", "s", "s", "r", "s", "s", "f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
