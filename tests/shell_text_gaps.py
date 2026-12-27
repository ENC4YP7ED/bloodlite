#!/usr/bin/env python3
"""Shell escape and error recovery regressions, each with a fresh file and restart."""
from pathlib import Path
import json
import sys
import tempfile
from open_gaps import info
from shell_text_compare import run


def cases():
    for label, command in [
        ("raw-escapes", r".help \r\n"),
        ("raw-escaped-tab", r".help \t"),
        ("hex-escape", r'.help "\x63rlf"'),
        ("octal-escape", r'.help "\143rlf"'),
        ("octet-escape", r'.help "ZZ\xff"'),
        ("nul-escape", r'.help "crlf\000zzz"'),
        ("unknown-escape", r'.help "cr\lf"'),
        ("backslash-space", r".help abc\ xyz"),
        ("comment-in-sql", "/*comment*/ .crlf on"),
        ("indented-with-sql", " .help crlf\nSELECT 7;"),
        ("invalid-after-sql", "SELECT 17; .crlf\nSELECT 7;"),
        ("indented", " .crlf on"),
        ("single-quote", r".help '\r\n'"),
        ("double-slashes", r'.help "\\r\\n"'),
        ("control-codes", r'.help "ZZ\v\f\a\b\n\t\r\d\s\z"'),
        ("hex-upper", r'.help "ZZ\X63"'),
        ("hex-short", r'.help "ZZ\x7"'),
        ("hex-long", r'.help "ZZ\x63a"'),
        ("hex-invalid", r'.help "ZZ\xz"'),
        ("octal-extra", r'.help "ZZ\1234"'),
        ("octal-eight", r'.help "ZZ\8"'),
        ("octal-overflow", r'.help "ZZ\777"'),
        ("octal-zero", r'.help "ZZ\400foo"'),
        ("zero-first", r'.help "\0abc"'),
        ("raw-utf8", r'.help "ZZ\xce\xa9"'),
        ("escaped-quote", r'.help "ZZ\"Z"'),
        ("terminal-backslash", '.help "ZZ\\'),
        ("adjacent-quotes", '.help "crlf""xxx"'),
        ("trailing-args", '.help "crlf"abc'),
        ("bad-before-insert", " .crlf on\nINSERT INTO t VALUES(41);\nSELECT 7;"),
        ("bad-before-update", " .help\nUPDATE t SET x=5;\nSELECT 8;"),
        ("bad-before-delete", " .mode csv\nDELETE FROM t;\nSELECT 9;"),
        ("bad-before-drop", " .headers on\nDROP TABLE t;\nSELECT 7;"),
        ("bad-unknown-dot", "SELECT 12; .bad\nDELETE FROM t;\nSELECT 8;"),
        ("bad-after-comment", " /*foo*/ .help crlf\nSELECT 7;"),
        ("bad-after-query", "SELECT 18;   /*hi*/ .help crlf;"),
        ("line-accounting", " .crlf on\nSELECT 2;\nSELECT bad;"),
        ("previous-comment", "\n-- comment\n .crlf on\nSELECT 17;"),
        ("nested-submission", " .crlf\n.help crlf\nSELECT 4; SELECT 5\n;\nSELECT 6;"),
        ("crlf-newline", " .crlf on\r\nSELECT 6;\r\nSELECT 9;"),
        ("trailing-blanks", " .crlf on   \nSELECT 7;   \nSELECT 8;"),
        ("trailing-comment", "\t.crlf on\nSELECT 1; --foo\nSELECT 9;"),
        ("multiline-comment", " .crlf on\nSELECT 4; /*foo\n*/\nSELECT 9;"),
        ("quoted-semicolon", " .help\nSELECT '1;\n2';\nSELECT 3;"),
        ("escaped-quotes", " .crlf\nSELECT 'a'';b';\nSELECT 8;"),
        ("comment-semicolon", " .help /*;*/\nDELETE FROM t;\nSELECT 9;"),
        ("two-errors", " .help crlf\nSELECT 1;\n .help crlf\nSELECT 2;\nSELECT 3;"),
        ("write-after-error", " .help xx\nUPDATE t SET x=8;\nINSERT INTO t VALUES(7);"),
        ("long-comment", "/*" + "Q" * 100 + "*/ .help crlf\nSELECT 6;\nSELECT 9;"),
    ]:
        for style in ["stdin", "argv"]:
            args, data = (["data.db", command], "") if style == "argv" else (["data.db"], command)
            yield label + "-" + style, (args, data)


def main():
    a, b = [Path(p).resolve() for p in sys.argv[1:3]]
    reports = []
    for name, step in cases():
        mismatches = []
        steps = [(["data.db"], "CREATE TABLE t(x); INSERT INTO t VALUES(4);"),
                 step, (["data.db"], "SELECT * FROM t; PRAGMA integrity_check;")]
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            for n, command in enumerate(steps):
                got = run(b, Path(right), command)
                ref = run(a, Path(left), command)
                for field in sorted(set(got) | set(ref)):
                    x, y = ref.get(field), got.get(field)
                    if x == y:
                        continue
                    offset = next((k for k, (u, v) in enumerate(zip(x or b"", y or b"")) if u != v),
                                  min(len(x or b""), len(y or b"")))
                    mismatches.append(dict(step=n, field=field, first_byte=offset,
                                           expected=info(x), actual=info(y)))
        reports.append(dict(name=name, steps=steps, differences=mismatches))
        if mismatches:
            print(name, [(d["step"], d["field"], d["first_byte"]) for d in mismatches])
    passed = sum(not r["differences"] for r in reports)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports), passed=passed, cases=reports),
                                               indent=2) + "\n")
    print(f"{passed}/{len(reports)} match")
    return int(passed != len(reports))


if __name__ == "__main__":
    raise SystemExit(main())
