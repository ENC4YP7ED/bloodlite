#!/usr/bin/env python3
"""Exercise delayed top-N projection across reopens with a pinned CLI oracle."""
import compare
import reopen_check


def cases():
    seeds = [-(1 << 60), -128, -1, 0, 1, 127, 128, 16383, 16384, 1 << 42, (1 << 63)-1]
    nums = ["NULL", "NULL", "-32769", "-32768", "-128", "-1", "0", "1",
            "16", "127", "128", "32767", "32768", "8388607", "2147483648",
            "-81392598726", "140737488355328", "9223372036854775807"]
    for width in (512, 1024, 4096, 65536):
        for style in ("ties", "mixed", "long", "widekey"):
            values = []
            ids = sorted(seeds + list(range(19300, 19413)))
            for i, rid in enumerate(ids):
                first = nums[i % (4 if style == "ties" else len(nums))]
                if style == "mixed" and i % 23 == 3:
                    first = "'text'"
                second = "NULL" if i % 11 == 0 else str((i * 11) % 17 - 8)
                msg = ("xy" * 74 if style == "long" else "v") + str(i)
                values.append(f"({rid},'{msg}',{first},{second},X'000AFF')")
            setup = (f"PRAGMA page_size={width};"
                     "CREATE TABLE t(k INTEGER PRIMARY KEY,msg TEXT,x INTEGER,y INTEGER,b BLOB);"
                     "INSERT INTO t VALUES " + ",".join(values) + ";")
            for j, (order, cap) in enumerate((
                ("x DESC NULLS LAST", "1"), ("x ASC NULLS LAST,y DESC", "7 OFFSET 3"),
                ("x DESC NULLS FIRST,y DESC NULLS LAST,k DESC", "14"),
                ("y, x DESC, k DESC", "11 OFFSET 15"), ("k DESC", "9"),
                ("x ASC NULLS FIRST", "128 OFFSET 1"),
            )):
                guard = " WHERE y>=-3" if style == "widekey" else ""
                sql = f"SELECT msg,k,x,y,k FROM t{guard} ORDER BY {order} LIMIT {cap};"
                yield f"{width}-{style}-{j}", [
                    compare.Step(setup), compare.Step(sql),
                    compare.Step("SELECT count(*),min(k),max(k) FROM t; PRAGMA integrity_check;"),
                ]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("rank-projection", cases(), "rank-projection.json"))
