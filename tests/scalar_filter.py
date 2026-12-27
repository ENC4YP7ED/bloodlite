#!/usr/bin/env python3
"""Exercise FILTER syntax, scalar call locations and aggregate fallbacks."""
import compare
import reopen_check


def cases():
    for i, op in enumerate((
        "abs(1)", "max(1,2)", "lower('X')", "coalesce(NULL,2)", "min(1)", "sum(3)",
        "MaX(1,2,3)", "count(*)", "min(8,3)", "group_concat(99)", "length('a')",
        "sha3_agg(3)", "typeof(NULL)", "json_array(7)", "printf('%d',8)",
    )):
        for j, cond in enumerate(('1','0','NULL','3 > 2')):
            sql = f"SELECT {op} FILTER (WHERE {cond});"
            yield f'call-{i}-{j}', [compare.Step(sql, ('-quote', '-header'))]
    for i, expr in enumerate((
        "abs(x) FILTER(WHERE 1)", "min(x) FILTER(WHERE x>1)",
        "max(1,x) filter(where x=2)", "sum(abs(x)) FILTER(WHERE x>1)",
        "count(DISTINCT x) FILTER(WHERE x>0)", "abs(x) AS filter",
        "abs(x) filter", "min(x) FILTER(WHERE 1) OVER()",
    )):
        yield f'table-{i}', [compare.Step("CREATE TABLE t(x); INSERT INTO t VALUES (1),(2),(3);"),
                             compare.Step("SELECT "+expr+" FROM t;"), compare.Step("SELECT * FROM t;")]


if __name__ == '__main__':
    raise SystemExit(reopen_check.main('scalar-filter', cases(), 'scalar-filter.json'))
