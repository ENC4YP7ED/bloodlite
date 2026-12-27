"""Retain live integer aggregates while rows and schema change under the statement."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY, score INTEGER, label TEXT)"
    read = ["s", "s", "r"]
    twice = read + read
    done = ["s", "s", "f", "@"]
    insert = "xINSERT INTO t VALUES "
    # Every unchanged query must also survive an early reset before SQLITE_DONE.
    for n in (3, 193):
        keys = [3 * i - n for i in range(n)]
        literal = [insert + ",".join(f"({k},{k},'row-{i}')" for i, k in enumerate(keys))]
        prepared = ["pINSERT INTO t VALUES(?1,?1,?2)"]
        for k in keys:
            prepared += [f"b{k}", "s", "r"]
        prepared += ["f"]
        for mode, puts in (("literal", literal), ("prepared", prepared)):
            setup = [create, "xBEGIN"] + puts + ["xCOMMIT"]
            for expr in ("count(*)", "min(k)", "max(k)", "sum(k)", "count(k)",
                         "min(score)", "max(score)", "sum(score)", "count(score)",
                         "sum(score) AS total", "max([score]) AS [high]", "sum(rowid)"):
                start = setup + [f"pSELECT {expr} FROM t", "s", "r"] + twice
                for label, change in (
                    ("rollback", ["xBEGIN", insert + "(1253,9999,'later')"] + read + ["xROLLBACK"]),
                    ("replace", ["xDELETE FROM t", insert + "(-100,NULL,'a'),(7,3,'b')"]),
                    ("schema", ["xDROP TABLE t", create, insert + "(-2,777,'after'),(3,-9,'new')"]),
                    ("update", [f"xUPDATE t SET score=NULL WHERE k={keys[0]}",
                                insert + "(1253,42,'plus')"]),
                ):
                    yield f"{mode}-{n}-{expr}-{label}", start + change + twice + done
    for desc, initial in (
        ("overflow", "(1,9223372036854775807,'a'),(7,1,'b'),(127,-2,'c')"),
        ("underflow", "(-7,-9223372036854775808,'a'),(0,-1,'b'),(9,4,'c')"),
        ("null", "(-3,NULL,'a'),(27,NULL,'b')"),
        ("sparse", "(-9223372036854775807,-1,'a'),(-1,0,'b'),(9223372036854775806,9,'c')"),
    ):
        for expr in ("sum(score)", "min(score)", "max(score)", "count(score)", "sum(k)", "sum(score) AS total"):
            setup = [create, insert + initial, f"pSELECT {expr} FROM t", "s", "r"]
            yield f"{desc}-{expr}", setup + twice + ["xDELETE FROM t"] + twice + [
                insert + "(-17,NULL,'a'),(4,-2,'b'),(88,19,'c')"] + twice + done


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
