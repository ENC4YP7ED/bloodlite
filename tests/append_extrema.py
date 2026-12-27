"""First/last rowid, cardinality and signed aggregate fallback on append runs."""
import exec_compare


def queries(column="id"):
    for op in ("min", "max", "count", "sum"):
        yield from [f"pSELECT {op}({column}) FROM events", "s", "s", "f"]


def histories():
    for width in (512, 4096, 65536):
        for shape, columns, key_first in (
            ("front", "id INTEGER PRIMARY KEY, score INT", True),
            ("back", "score INT, id INTEGER PRIMARY KEY", False),
        ):
            setup = [f"xPRAGMA page_size={width}", f"xCREATE TABLE events({columns})"]
            prefix = "INSERT INTO events VALUES"
            for name, keys in (
                ("one", [17]), ("zero", [0]), ("negative", [-123, -3, -1]),
                ("dense", list(range(127, 135))), ("signed", list(range(-3, 5))),
                ("extreme", [-2147483648, -9, 0, 7, 2147483647]),
                ("split", list(range(2000, 2450))), ("gaps", list(range(-600, 600, 7))),
            ):
                rows = [(k, 0) if key_first else (0, k) for k in keys]
                literal = "x" + prefix + ",".join(f"({a},{b})" for a,b in rows)
                prepared = ["p" + prefix + ("(?1,?2)" if key_first else "(?2,?1)")]
                for k in keys:
                    prepared.extend([f"b{k}", "s", "r"])
                prepared.append("f")
                for mode, insert in (("literal", [literal]), ("prepared", prepared)):
                    tag = f"{width}-{shape}-{name}-{mode}"
                    yield tag, setup + ["xBEGIN"] + insert + list(queries()) + [
                        "xCOMMIT", "@"] + list(queries("score")) + ["@"]
            for name, keys in (
                ("sum-overflow", [999999999999999980+i for i in range(14)]),
                ("sum-negative-overflow", [-999999999999999980+i for i in range(14)]),
                ("sum-safe", [888888888888888888+i for i in range(10)]),
            ):
                rows = [(k, 1) if key_first else (1, k) for k in keys]
                command = "x" + prefix + ",".join(f"({a},{b})" for a,b in rows)
                yield f"{width}-{shape}-{name}", setup + [command] + list(queries()) + ["@"]


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
