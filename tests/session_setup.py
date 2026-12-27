"""Compare first-use prepared insert metadata, errors and transaction state."""
import sys
import exec_compare


def histories():
    for width in (1, 2, 4, 8, 24, 60, 61):
        fields = ["id INTEGER PRIMARY KEY"] + [f"field{i} INTEGER" for i in range(1, width)]
        create = "xCREATE TABLE data(" + ",".join(fields) + ");"
        named = [f"?{j}" for j in range(1, width+1)]
        for label, params in [
            ("ordinal", named),
            ("anonymous", ["?"] * width),
            ("reversed", list(reversed(named))),
            ("shared", ["?1"] * width),
            ("mixed", [p if i % 2 else "?" for i, p in enumerate(named)]),
            ("zeros", [f"?{j:04}" for j in range(1, width+1)]),
        ]:
            stmt = "pinSeRt INTO data VALUES ( " + ", ".join(params) + " ); SELECT 1"
            for end in ("COMMIT", "ROLLBACK"):
                yield f"{width}-{label}-{end}", [
                    create, "@", stmt, "xBEGIN", "b19", "s", "r", "b7", "s", "r", "@",
                    "x"+end, "@", "b33", "s", "f", "@", "pSELECT * FROM data ORDER BY id",
                    "s", "s", "s", "f", "@",
                ]
    for name in ("data", "MiXeD", "北"):
        create = f"xCREATE TABLE {name}(id INTEGER PRIMARY KEY,v TEXT)"
        stmt = f"pINSERT INTO {name} VALUES(?1,?2)"
        for label, changes in [
            ("index", [f"xCREATE INDEX i ON {name}(v)"]),
            ("readonly", ["xPRAGMA query_only=ON"]),
            ("savepoint", ["xSAVEPOINT x", "xRELEASE x"]),
            ("rollback", ["xBEGIN", "xROLLBACK"]),
        ]:
            yield f"{name}-{label}", [create, stmt, "b12", *changes, "s", "r", "b13", "s", "f", "@"]
        for j, suffix in enumerate(["?0,?", "?32767,?", "?1", "?1,?2,?3", "?,", "?1,?2,"]):
            yield f"{name}-invalid-{j}", [create, f"pINSERT INTO {name} VALUES({suffix})", "@"]


def retained_diagnostics():
    # The reference library reports a transient diagnostic after it recompiles
    # a retained statement. Capture status, message and image independently.
    for name in ("data", "MiXeD", "北"):
        create = f"xCREATE TABLE {name}(id INTEGER PRIMARY KEY,v TEXT)"
        stmt = f"pINSERT INTO {name} VALUES(?1,?2)"
        for label, changes in [
            ("recreate", [f"xDROP TABLE {name}", create]),
            ("other-table", ["xCREATE TABLE other(z)"]),
            ("schema-version", ["xPRAGMA schema_version=4"]),
        ]:
            yield f"{name}-{label}", [create, stmt, "b12", *changes, "s", "r", "b13", "s", "f", "@"]


if __name__ == "__main__":
    gaps = "--gaps" in sys.argv
    if gaps:
        sys.argv.remove("--gaps")
    exec_compare.histories = retained_diagnostics if gaps else histories
    raise SystemExit(exec_compare.main())
