"""Compact staged SQL, integer-cache boundaries, fallback and restart images."""
import exec_compare


def histories():
    for width in (512, 1024, 4096, 65536):
        for name in ("t", "measurements"):
            setup = [f"xPRAGMA page_size={width}",
                     f"xCREATE TABLE {name}(id INTEGER PRIMARY KEY, label TEXT, score INT)"]
            put = f"xINSERT INTO {name} VALUES "
            inspect = ["@", f"pSELECT id, label, score FROM {name} ORDER BY id", "s", "s", "s", "f",
                       f"pSELECT score FROM {name} WHERE id=?1", "b127", "s", "f",
                       f"pSELECT sum(id) FROM {name}", "s", "f",
                       f"pSELECT sum(score) FROM {name}", "s", "f", "@"]
            retained = f"pINSERT INTO {name} VALUES (?1,?2,?3)"
            yield f"{width}-{name}-cookie", setup + [retained, "b127", "xPRAGMA schema_version=40",
                put + "(1,'a',1) RETURNING id", "xBEGIN", f"xDELETE FROM {name}", "xROLLBACK",
                "@", "s", "f"] + inspect
            for length in (32, 127, 128, 129, 153, 154, 155):
                pair = "(127,'á',-1),(128,'🍎',32768)"
                value = pair + " " * (length - len(pair.encode()))
                for label, ending in (("normal", "xCOMMIT"), ("undo", "xROLLBACK")):
                    yield f"{width}-{name}-{length}-{label}", setup + [
                        "xBEGIN", put + value, ending] + inspect
            for label, value in (
                    ("signed", "(-99,'start',0),(-1,'',1),(0,'é',-128),(127,'ok',-129)"),
                    ("sparse", "(1,'a',1),(128,'b',2),(123456789012345678,'c',3)"),
                    ("escape", "(127,'a',2),(128,'b''c',3)"),
                    ("collision", "(127,'a',1),(127,'b',2)"),
                    ("syntax", "(127,'a',1),(128,'b',2) invalid"),
                    ("coerce", "(127,'a',1),(128,'b','-123')"),
                    ("extra", "(127,'a',1),(128,'b',2); DELETE FROM " + name + " WHERE id=128;"),
                    ("arity", "(127,'a',1),(128,'b')"),
                    ("reversed", "(128,'a',1),(127,'b',2)"),
                    ("expression", "(127,'a',1),(128,'b',2+3)")):
                yield f"{width}-{name}-{label}", setup + [put + "(1,'keep',42)", "xBEGIN",
                    put + value, "xCOMMIT"] + inspect


if __name__ == "__main__":
    exec_compare.histories = histories
    raise SystemExit(exec_compare.main())
