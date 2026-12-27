#!/usr/bin/env python3
"""Check basic column definitions, fallback and serialization before and after writes."""
import exec_compare


def histories():
    for dtype in ("", "integer", "INT", "text", "BLOB", "numeric", "real", "varchar(6)", "big int", "integer NOT NULL"):
        for key in ("id INTEGER PRIMARY KEY", "k integer primary key", "k TEXT", "k", "k INT PRIMARY KEY"):
            for name in ("tag", '"T""ag"', "[z]", "名前"):
                cols = key + ", " + name + (" " + dtype if dtype else "") + ", info"
                commands = [
                    "x/*ddl*/ cReAtE TABLE [t] (" + cols + ");", "@",
                    "pSELECT sql,rootpage FROM sqlite_schema ORDER BY rowid", "s", "s", "f",
                    "pPRAGMA table_info(t)", "s", "s", "s", "s", "f",
                    "xINSERT INTO t VALUES (7, '009', x'af')", "@",
                    "pSELECT rowid, *,typeof(" + name + ") FROM t", "s", "s", "f",
                    "xBEGIN", "xDELETE FROM t", "xROLLBACK", "@"
                ]
                yield cols, commands
    for cols in ("k INTEGER PRIMARY KEY DESC, x", "k INTEGER PRIMARY KEY ASC, z", "k INTEGER, u UNIQUE",
                 "k DEFAULT 2, t", "k COLLATE NOCASE", "k TEXT CHECK(length(k)>0)", "k INTEGER PRIMARY KEY AUTOINCREMENT",
                 "k INTEGER PRIMARY KEY ON CONFLICT IGNORE", "k, k", "k, K", "k,", "k int, t integer, PRIMARY KEY(t)",
                 "k REAL, q NUMERIC, n INTEGER PRIMARY KEY", "k, l, m, n", "k /*note*/ integer primary key, m text",
                 "k INTEGER PRIMARY KEY, b INTEGER PRIMARY KEY", "k BLOB, b TEXT GENERATED ALWAYS AS (hex(k)) STORED"):
        yield cols, ["xCREATE TABLE t(" + cols + ")", "xCREATE TABLE extra(id)", "@",
                     "pSELECT sql FROM sqlite_schema ORDER BY rowid", "s", "s", "f"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
