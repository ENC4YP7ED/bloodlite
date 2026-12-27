"""Schema invalidation while a scalar aggregate is retained."""
import exec_compare


def histories():
    create = "xCREATE TABLE data(id INTEGER PRIMARY KEY, score INT)"
    for op in ("sum(score)", "count(*)", "min(id)", "max(score)"):
        prep = f"pSELECT {op} FROM data"
        for label, change in (
            ("other", ["xCREATE TABLE other(z)"]),
            ("autoindex", ["xCREATE TABLE other(z UNIQUE)"]),
            ("index", ["xCREATE INDEX ix ON data(score)"]),
            ("index-then-drop", ["xCREATE INDEX ix ON data(score)", "xDROP INDEX ix"]),
            ("index-after", ["xCREATE TABLE other(z)", "xCREATE INDEX ix ON data(score)"]),
            ("rebuild", ["xDROP TABLE data", create, "xINSERT INTO data VALUES(5,60)"]),
            ("manual-version", ["xPRAGMA schema_version=40"]),
            ("manual-reload", ["xPRAGMA schema_version=40", "xSELECT * FROM data"]),
            ("user-version", ["xPRAGMA user_version=40"]),
            ("commit", ["xBEGIN", "xCREATE TABLE other(z)", "xCOMMIT"]),
            ("rollback", ["xBEGIN", "xCREATE TABLE other(z)", "xROLLBACK"]),
            ("pragma", ["xPRAGMA foreign_keys=OFF", "xCREATE TABLE other(z)"]),
            ("twice", ["xCREATE TABLE w(z)", "s", "s", "r", "xCREATE TABLE q(z)"]),
            ("drop", ["xDROP TABLE data"]),
        ):
            for prior in ([],["s", "s","r"]):
                yield f"{op}-{label}-{len(prior)}", [create, "xINSERT INTO data VALUES(1,42),(2,-9)",
                    prep, *prior, *change, "s", "s", "r", "s", "s", "f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
