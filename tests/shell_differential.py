#!/usr/bin/env python3
"""Compare shell output modes as bytes, including whitespace and control bytes."""
import argparse
from pathlib import Path
import subprocess

SQL = (
    "SELECT 1 AS id, 'Alice' AS name, NULL AS optional, 3.14 AS v UNION ALL SELECT -22,'B',17,12.0;",
    "SELECT 'a&b<q>\"''|$[x]{z}\\!' AS \"1st val\", 'A'||char(9)||'B'||char(10)||'C' AS \"a b\", '' AS x, x'414243' AS \"select\", NULL AS n;",
    "SELECT 12 AS num, 'é東🙃' AS v, x'00FFaB' AS b, NULL AS f;",
    "SELECT 12 AS num, 'é東🙃' AS v, x'00FFaB' AS b, NULL AS f WHERE 0;",
    "SELECT 'foo' AS a, 123 AS b UNION ALL SELECT 'X',NULL UNION ALL SELECT '', 'abc';",
    "SELECT 'a,b' AS a, 'a|b' AS b, 'a::b' AS c, '' AS d, NULL AS e;",
    "SELECT 'ée' AS x, '東' AS x, '😃' AS x, 'é' AS x, '🙂🏽' AS x, '  ' AS x, '' AS x, 'abc' AS y, 44 AS zzz;",
    "SELECT NULL AS empty, '' AS other, x'' AS B;",
    "SELECT 1 AS \"東\", 'Y' AS \"é\", 'A'||char(10)||'B'||char(10) AS name, NULL AS \"n\";",
    "SELECT 1 AS abc,'xyz' AS \"x y\",3 AS \"select\",4 AS \"_n\", 5 AS \"A$B\", 6 AS \"über\";",
    "SELECT 'a'||char(13,10)||'b'||char(10)||char(10)||'c' AS x, 12 AS num;",
    "SELECT char(1,2,7,8,9,10,11,12,13,31,34,36,92,127) AS x,x'00ab41' AS b;",
)
MODES = ('column', 'box', 'markdown', 'table', 'line', 'html', 'insert', 'ascii', 'qbox', 'tcl')
CONFIG = ('', '.headers on\n', '.headers off\n',
          '.headers on\n.nullvalue "n a"\n.separator "::" "END"\n')


def cases():
    for mode in MODES + ('list', 'csv', 'json', 'quote', 'tabs'):
        for i, sql in enumerate(SQL):
            for j, config in enumerate(CONFIG):
                yield (mode, i, j), f'.mode {mode}\n{config}{sql}\n'
    yield ('insert', 'target'), '.mode insert "strange table"\n.headers on\n' + SQL[9] + '\n'


def result(binary, script):
    proc = subprocess.run([str(binary.resolve()), ':memory:'], input=script.encode(),
                          capture_output=True, timeout=10)
    return proc.returncode, proc.stdout, proc.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3', type=Path)
    parser.add_argument('bloodlite', type=Path)
    args = parser.parse_args()
    passed = failed = 0
    for name, script in cases():
        a = result(args.sqlite3, script)
        b = result(args.bloodlite, script)
        if a != b:
            failed += 1
            index = next((i for i in range(min(len(a[1]), len(b[1]))) if a[1][i] != b[1][i]), min(len(a[1]), len(b[1])))
            print(f'FAIL {name} offset {index}: {a[1][index:index+24]!r} vs {b[1][index:index+24]!r} stderr {a[2][:100]!r} vs {b[2][:100]!r}')
        else:
            passed += 1
    print(f'{passed} passed, {failed} failed')
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(main())
