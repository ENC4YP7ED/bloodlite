"""Exercise integer prefix decoding and top-N pruning on reopened pages."""
import compare
import reopen_check


def cases():
    ids = sorted({boundary + delta for boundary in
                  (-16384, -1, 0, 128, 16384, 2097152, 268435456)
                  for delta in range(-2, 3)} | set(range(18000, 18081)))
    nums = [-32768, -129, -128, -1, 2, 127, 128, 32767]
    mixed = nums + ["NULL", 0, 1, -32769, 32768, 8388608, 1 << 42]
    layouts = [
        ("k INTEGER PRIMARY KEY,a INT,b INT,note TEXT", "k,a,b,note", "k"),
        ("a INT,b INT,k INTEGER PRIMARY KEY,note TEXT", "k,a,b,note", "k"),
        ("a INT,b INT,note TEXT", "rowid,a,b,note", "rowid"),
    ]
    for width in (512, 4096, 65536):
        for layout, (fields, columns, key) in enumerate(layouts):
            for mode, domain in enumerate([nums, mixed]):
                values = [
                    f"({rid},{domain[i % len(domain)]},"
                    f"{domain[(i // 3) % len(domain)]},'v{i}')"
                    for i, rid in enumerate(ids)]
                seed = (f"PRAGMA page_size={width}; CREATE TABLE t({fields});"
                        f"INSERT INTO t({columns}) VALUES " + ",".join(values) + ";")
                queries = [
                    f"SELECT {key},note FROM t ORDER BY a,b DESC,{key} LIMIT 7;",
                    f"SELECT {key},b FROM t ORDER BY b DESC,{key} DESC LIMIT 20;",
                    f"SELECT note,b FROM t WHERE b>=-128 ORDER BY a DESC,b,{key} DESC LIMIT 8 OFFSET 2;",
                    "SELECT note FROM t WHERE a<2 ORDER BY b NULLS LAST,a DESC LIMIT 17;",
                    "SELECT a,b FROM t ORDER BY a DESC NULLS FIRST LIMIT 15 OFFSET 3;",
                    "SELECT a,count(b),sum(b) FROM t GROUP BY a ORDER BY a;",
                    f"SELECT min({key}),max({key}),sum(b) FROM t;",
                    "SELECT count(*),sum(a),sum(b),min(a),max(b) FROM t WHERE b>-32768;",
                ]
                for index, sql in enumerate(queries):
                    yield f"{width}-{layout}-{mode}-{index}", [
                        compare.Step(seed), compare.Step(sql),
                        compare.Step("PRAGMA integrity_check;SELECT count(*) FROM t;"),
                    ]


if __name__ == "__main__":
    raise SystemExit(reopen_check.main("packed-prefix", cases(), "packed-prefix.json"))
