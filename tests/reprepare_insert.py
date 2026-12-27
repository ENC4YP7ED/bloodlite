"""Retained positional inserts across schema changes, reset and first reuse."""
import exec_compare


def histories():
    create = "xCREATE TABLE data(id INTEGER PRIMARY KEY, payload TEXT)"
    for params in ("?,?", "?1,?2", "?0001,?", ":id,:value", "?1,?1"):
        prepared = "pINSERT INTO data VALUES(" + params + ")"
        for label, change in (
            ("other", ["xCREATE TABLE other(z)"]),
            ("autoindex", ["xCREATE TABLE other(z UNIQUE)"]),
            ("create-view", ["xCREATE VIEW v AS SELECT * FROM data"]),
            ("create-index", ["xCREATE INDEX ix ON data(payload)"]),
            ("create-unique", ["xCREATE UNIQUE INDEX ix ON data(payload)"]),
            ("index-recreate", ["xCREATE INDEX ix ON data(payload)", "xDROP INDEX ix"]),
            ("index-after", ["xCREATE TABLE other(z)", "xCREATE INDEX ix ON data(payload)"]),
            ("rebuild", ["xDROP TABLE data", create]),
            ("retype", ["xDROP TABLE data", "xCREATE TABLE data(id INTEGER PRIMARY KEY, payload INT)"]),
            ("pragma", ["xPRAGMA schema_version=40"]),
            ("reloaded-ddl", ["xPRAGMA schema_version=40", "xCREATE TABLE other(z)"]),
            ("reloaded-read", ["xPRAGMA schema_version=40", "xSELECT * FROM data"]),
            ("reloaded-write", ["xPRAGMA schema_version=40", "xINSERT INTO data VALUES(5,NULL)"]),
            ("no-reload", ["xPRAGMA schema_version=40", "xPRAGMA user_version=1"]),
            ("constant", ["xPRAGMA schema_version=40", "xSELECT 1"]),
            ("non-schema", ["xPRAGMA user_version=40"]),
            ("noop", ["xCREATE TABLE IF NOT EXISTS data(other)"]),
            ("tx-commit", ["xBEGIN", "xCREATE TABLE other(z)", "xCOMMIT"]),
            ("tx-rollback", ["xBEGIN", "xCREATE TABLE other(z)", "xROLLBACK"]),
            ("ddl-fail", ["xCREATE TABLE data(z)"]),
            ("stale-error", ["xCREATE TABLE w(z)", "xCREATE TABLE data(z)"]),
            ("twice", ["xCREATE TABLE w(z)", "s", "r", "b16", "xCREATE TABLE q(z)"]),
            ("two-versions", ["xPRAGMA schema_version=40", "s", "r", "b16", "xPRAGMA schema_version=41"]),
            ("rename", ["xALTER TABLE data RENAME COLUMN payload TO body"]),
            ("index-drop", ["xCREATE INDEX ix ON data(payload)", "s", "r", "b16", "xDROP INDEX ix"]),
            ("non-expiring", ["xPRAGMA user_version=9", "xCREATE TABLE w(z)"]),
            ("setting-read", ["xPRAGMA foreign_keys", "xCREATE TABLE w(z)"]),
            ("setting-assign", ["xPRAGMA foreign_keys=OFF", "xCREATE TABLE w(z)"]),
            ("already-configured", ["xPRAGMA query_only=OFF", "xCREATE TABLE w(z)"]),
            ("error", ["xCREATE TABLE other(z)", "xINSERT INTO data VALUES(12,NULL)"]),
        ):
            yield f"{params}-{label}", [create, prepared, "b12", *change,
                "s", "r", "b13", "s", "f", "@", "pSELECT * FROM data ORDER BY id", "s", "s", "f", "@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
