"""Verify short VALUES dispatch and private page headers across right-edge splits."""
import exec_compare


def histories():
    for width in (512, 1024, 4096, 65536):
        setup = [f"xPRAGMA page_size={width}",
                 "xCREATE TABLE t(k INTEGER PRIMARY KEY, score INT, label TEXT)"]
        start = "xINSERT INTO t VALUES "
        check = ["@", "pSELECT k, score, label FROM t ORDER BY k", "s", "s", "f",
                 "pSELECT sum(score) FROM t", "s", "s", "f", "@"]
        for label, sql in (
            ("quoted", "(1,255,'a),b')"),
            ("escaped", "(1,256,'a''),b')"),
            ("pair", "(1,0,'a'),(2,1,'b')"),
            ("spaces", "(1,-129,'a') , (2,+32767,'b')"),
            ("comment", "(1,1,'a') /* ), */,(2,-32769,'b')"),
            ("near", "(1,0,'a'),(127,128,'y'),(128,-128,'z')"),
            ("collision", "(1,0,'a'),(1,1,'b')"),
            ("overflow", "(1,9223372036854775807,'a'),(2,-1,'b')"),
            ("suffix", "(1,0,'a'),(2,1,'b') RETURNING k"),
        ):
            for action in ("COMMIT", "ROLLBACK"):
                yield f"{width}-{label}-{action}", setup+["xBEGIN", start+sql, "x"+action]+check
        values = (0, 1, -128, 127, -129, 128, -32768, 32767, 32768, -32769, 8388608)
        for n in (19, 127, 128, 179, 351, 512):
            items = [f"({i},{values[i%len(values)]},'row-{i}')" for i in range(1,n+1)]
            for mode in ("full", "undo", "prefix"):
                prefix = [] if mode!="prefix" else [start+"(-1,7,'first')"]
                tx = ["xBEGIN", start+",".join(items), "xROLLBACK" if mode=="undo" else "xCOMMIT"]
                yield f"{width}-{n}-{mode}", setup + prefix + tx + check


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
