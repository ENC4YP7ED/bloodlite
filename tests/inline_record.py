"""Compact integer and text records, serial tag boundaries and fallback."""
import exec_compare


def histories():
    for width in (512,4096,65536):
        for size in (1,2,3,4,5,6,7,8,9):
            cols = [f"v{k} INTEGER" for k in range(size)]
            for pk in (-1,0) if size == 1 else (-1,0,size-1):
                fields = cols.copy()
                if pk >= 0:
                    fields[pk] += " PRIMARY KEY"
                initial = [f"xPRAGMA page_size={width}", f"xCREATE TABLE records({','.join(fields)})"]
                for seed in (-1,0,1,128,32768,8388608,2147483648,140737488355328):
                    values = [str(1-k%2) for k in range(size)]
                    values[size//2] = str(seed)
                    if pk>=0:
                        values[pk]=str(-seed-2)
                    insert = "xINSERT INTO records VALUES ( " + ", ".join(values) + " );"
                    yield f"integer-{width}-{size}-{pk}-{seed}", initial + [
                        "xBEGIN", insert, "xCOMMIT", "@", "pSELECT rowid, * FROM records", "s", "s", "f",
                        "xBEGIN", insert, "xROLLBACK", "@"]
        for kind in ("INT", "INTEGER", "NUMERIC", "BLOB", "REAL", ""):
            init=[f"xPRAGMA page_size={width}",f"xCREATE TABLE marks (k INTEGER PRIMARY KEY, a {kind}, b {kind}, c TEXT)"]
            for val in ("'é🤍'", "''", "'it''s'", "'a,b;)'", "'"+"x"*57+"'", "'"+"x"*58+"'"):
                for body in ("+1,-2", "-129,+32767", "8388607,-2147483648", "-2147483649,2",
                             "11,999999999999999999", "11,1000000000000000000", "11,NULL", "3,2+1"):
                    cmd=f"xINSERT INTO marks VALUES (-900, {body}, {val})"
                    yield f"tail-{width}-{kind}-{val}-{body}",init+[
                        "xBEGIN",cmd,"xCOMMIT","@", "pSELECT *,typeof(a),typeof(b) FROM marks", "s","s","f",
                        "xINSERT INTO marks VALUES (5,0,0,'after')", "@"]
        init=[f"xPRAGMA page_size={width}","xCREATE TABLE m(k INTEGER PRIMARY KEY,n INT,v TEXT)"]
        for n in (1,7,17,50):
            for end in ("", " trailing", "; SELECT 1", ", (100,7,'other')", ",(100,7)", "; -- tail"):
                pre=["xBEGIN"]+[f"xINSERT INTO m VALUES ({k},-128,'abc')" for k in range(1,n+1)]
                yield f"prefix-{width}-{n}-{end}",init+pre+[
                    f"xINSERT INTO m VALUES ({n+1},255,'abc'){end}", "@", "xROLLBACK", "@"]


if __name__=="__main__":
    exec_compare.histories=histories
    raise SystemExit(exec_compare.main())
