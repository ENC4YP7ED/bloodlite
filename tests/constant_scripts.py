#!/usr/bin/env python3
"""Compare literal-only shell batches, late fallback, argv boundaries and reopens."""
import itertools, json, subprocess, sys, tempfile
from pathlib import Path


def scripts():
    yield "SELECT 000,00123,999999999999999999,000000000000000000;"
    yield "SeLECt\t'' , NULL, True, fAlse,'å漢😀','a''b',';;','|', 'a;b' ;\n SELECT 9"
    yield "SELECT 'plain text', '\"', '''', 'it''s me';"
    yield "select'no-space',false;"
    yield "SELECT " + ",".join(str(i) for i in range(64)) + ";"
    yield "SELECT " + ",".join(str(i) for i in range(65)) + ";"
    yield "".join(f"SELECT {i},'text-{i}',NULL;\n" for i in range(141))
    for tail in [
        "1+2", "00010.1", "3e-01", "0xabc", "1_2", "-42", "9223372036854775807",
        "'' AS value", "TRUE AND FALSE", "1 /* ok */", "1 -- comment\n", "'foo\nbar'",
        "'a\tb'", "NULL,/* skip */1", "1 UNION ALL SELECT 2", "21 LIMIT 0", "30 WHERE 1",
        "1 FROM no_such", "1,", "7 AS", "1+",
    ]:
        yield f"SELECT 'prefix',003; SELECT {tail};"
    yield "SELECT 'prefix'; CREATE TABLE a(x); INSERT INTO a VALUES ('test'); SELECT x FROM a;"
    yield "SELECT 1;\n.mode csv\nSELECT 'A,B';"
    yield "SELECT 1;\n.print after"
    yield "SELECT 'x' /* hi */ , 2 -- comment;\n;"
    yield "SELECT 'x' /* multi */ /* hi */ , 2 /* ok */;"
    yield "SELECT 1 -- terminator is in comment;"
    yield "SELECT 2 /* unclosed comment;"



def run(engine, database, flags, script, source):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def invoke(args, stdin=b""):
            p = subprocess.run([engine, *args], input=stdin, cwd=root, capture_output=True)
            return dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr,
                        files={f.name:f.read_bytes() for f in root.iterdir() if f.is_file()})
        args = [*flags, database]
        if source == "stdin":
            result = invoke(args, (script+"\n").encode())
        else:
            result = invoke([*args,script])
        if "case.db" in result["files"] and result["files"]["case.db"]:
            result["restart"] = invoke([database,"SELECT * FROM a;"])
        return result


def main():
    ref, candidate = [str(Path(p).resolve()) for p in sys.argv[1:3]]
    report = []
    cases = itertools.product(scripts(), [":memory:", "case.db"], ["stdin", "argv"])
    for script, database, source in cases:
        for flags in [[], ["-header","-csv"], ["-separator","<>","-nullvalue","n/a"]]:
            if source=="argv" and "\n." in script:
                continue
            x, y = [run(exe, database, flags, script, source) for exe in (ref, candidate)]
            different = [k for k in x.keys() | y.keys() if x.get(k) != y.get(k)]
            if different:
                key = different[0]
                print(repr(script[:80]), database, source, flags, different,
                      repr(x.get(key))[:96], repr(y.get(key))[:96])
            report.append(dict(script=script, database=database, source=source,
                               flags=flags, differences=different))
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+"\n")
    exact=sum(not row["differences"] for row in report)
    print(f"{exact}/{len(report)} exact constant scripts")
    return int(exact != len(report))


if __name__ == "__main__":
    raise SystemExit(main())
