"""Check return, connection diagnostics and image when an idle statement is destroyed."""
import exec_compare


def histories():
    create = "xCREATE TABLE t(k INTEGER PRIMARY KEY, s TEXT NOT NULL)"
    put = "xINSERT INTO t VALUES(1,'first')"
    for extended in (0, 1):
        for label, sequence in (
            ("unique", ["pINSERT INTO t VALUES(1,'duplicate')", "s", "r"]),
            ("null", ["pINSERT INTO t VALUES(3,NULL)", "s", "r"]),
            ("overflow", ["pSELECT abs(-9223372036854775808)", "s", "r"]),
            ("range", ["pSELECT 17", "b19"]),
            ("exec", ["pSELECT 31", put]),
            ("parse", ["pSELECT 31", "xTHIS IS INVALID"]),
            ("reset-exec", ["pSELECT 31", "s", "r", put]),
        ):
            for n in range(3):
                yield f"{label}-{extended}-{n}", [create, put, f"e{extended}"] + sequence + ["r"] * n + ["f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
