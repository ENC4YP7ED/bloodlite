#!/usr/bin/env python3
"""Exercise REGEXP, NOT REGEXP, regexp() and regexpi() against a reference shell."""
from pathlib import Path
import argparse
import subprocess

pairs=[('a','a|b'),('ab','^a|b$'),('ab','a^b'),('a^b','a^b'),('a$b','a$b'),('a','a$|b'),('a','a|^b'),('a','(^a$)'),('abc','^abc$'),('abc','c$'),('','^$'),('','a{0}'),('a','a{}'),('a','a{1,1}'),('a','a{0,}'),('a','a{1,0}'),('','a{,2}'),('','a{,}'),('a','a{'),('1','\\d'),('s','\\s'),('A','\\w'),('!','\\W'),('é','\\W'),('a','\\B'),('a','\\a'),('a','\\f'),('a','\\v'),('a','\\r'),('a','\\n'),('a','\\t'),('a','\\x'),('a','\\u'),('a','\\.'),('a','\\1'),('a','\\p'),('a','\\_'),('a','\\ '),('a','\\?'),('a','\\^'),('a','\\('),('a','\\)last'),('a','\\-'),('a','[]'),('a','[]]'),('a','[a-]'),('a','[-a]'),('a','[a-z]'),('a','[z-a]'),('a','[\\d]'),('a','a|'),('x','|b'),('a','()'),('a','*a'),('a','{1,2}'),('a','}'),('\n','.'),('A','[A-Z]+'),('A','\\x41'),('🐸','.'), ('ab', 'a+?b')]

pairs += [(s,p) for s in ["a","abc","🩸","🩸ab","AB","é_1","CAT","foo","AB52","123","", "x1y","aab","abc12","bbb"] for p in ["a","^a","a$","^a$","a.*b","^[A-Z]{2}\\d{2}$","(foo|bar)","\\bcat\\b","abc|def","(?i)cat","a+b?","\\w+","\\s+","[^a-c]+","^(a|ab)+b?$","^.$","^..$","\\d{1,2}","^([A-Z]|\\d)+$","^a|b$","^é","[A-Z]{2,3}","a{2,}","[0-9]","\\\\","^a*?$","[[:digit:]]"]]


def run(exe, sql):
    result = subprocess.run(
        [str(exe.resolve()), ":memory:", sql],
        capture_output=True, timeout=5, check=False,
    )
    return result.returncode, result.stdout, result.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3", type=Path)
    parser.add_argument("bloodlite", type=Path)
    args = parser.parse_args()
    statements = [
        "SELECT NULL REGEXP 'a', 'abc' REGEXP NULL, regexp(NULL,1),regexpi('x',NULL);",
        "SELECT regexp('a');",
        "SELECT regexpi('x','x','x');",
        "SELECT 12 REGEXP '^[0-9]+$', '🩸blood' NOT REGEXP '^blood', 'A' REGEXP '[a-z]';",
        "SELECT 'abcd123' REGEXP '^(ab|cd)+[0-9]{2,4}$';",
    ]
    for value, pattern in pairs:
        pat = pattern.replace("'", "''")
        text = value.replace("'", "''")
        statements.append(
            f"SELECT regexp('{pat}','{text}'),regexpi('{pat}','{text}'),"
            f"'{text}' REGEXP '{pat}', '{text}' NOT REGEXP '{pat}';"
        )
    failures = 0
    for sql in statements:
        expected = run(args.sqlite3, sql)
        actual = run(args.bloodlite, sql)
        if expected != actual:
            print("FAIL", sql)
            print("SQLite", repr(expected))
            print("BloodLite", repr(actual))
            failures += 1
    print(f"{len(statements) - failures} passed, {failures} failed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
