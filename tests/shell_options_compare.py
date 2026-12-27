#!/usr/bin/env python3
"""Exercise CLI dot formatting options as byte-for-byte stdin transcripts."""
import argparse
from collections import Counter
import itertools
from pathlib import Path
import subprocess
import tempfile

MODES=('list','csv','tabs','quote','json','html','line','ascii','tcl','insert',
       'column','table','box','qbox','markdown')
GRID=('column','table','box','qbox','markdown')
DATA=(
    "SELECT 7 AS id,'ok' AS label,NULL AS extra;",
    "SELECT 1 AS a,'abc defghi' AS text,NULL as z UNION ALL SELECT -123,'xyz',42;",
    "SELECT 'abcd' AS x, 12 AS n, 'abcdefghi' AS s UNION ALL SELECT 'xy',-28,'ab' UNION ALL SELECT 'zz',34,NULL;",
    "SELECT 'precise' AS longertext, 'foo bar baz' AS name, '03' AS d UNION ALL SELECT 'alpha', 'beta', '2';",
    "SELECT 1 AS a,2 AS b,3 AS c WHERE 0;",
    "SELECT 'a,b' AS a, 'a|b' AS b, 'a::b' AS c, '' AS d, NULL AS e;",
    "SELECT 'A'||char(10)||'B' AS a,'x'||char(9)||'y' AS b, -5 AS c;",
    "SELECT 'é💚' AS text, '東' AS x, NULL AS a;",
)
def cases():
    for m in MODES:
        for i,s in enumerate(DATA[:6]):
            for cmd in ['.headers on','.headers off','.headers always','.headers 1','.headers yes','.header true']:
                yield 'headers',m,i,f'.mode {m}\n{cmd}\n{s}\n'
            for cmd in ['.nullvalue ""','.nullvalue "not here"',".nullvalue '?!'",'.separator "" ""','.separator ""',' .separator "::" "<eol>"'.strip(),
                        '.separator "\\t" "\\r\\n"', ".separator '\\t' '\\n'",'.separator "|" ""']:
                yield 'separator',m,i,f'.mode {m}\n{cmd}\n{s}\n'
            for cmd in ['--rowcount on','--rowcount off','--title on','--title off','--title always','--null "nope"']:
                yield 'mode',m,i,f'.mode {m} {cmd}\n{s}\n'
        for before in ['.nullvalue nil','.separator "@" "end"','.headers on','.headers off','.headers always','.width 4 6 8']:
            yield 'switch',m,0,f'{before}\n.mode {m}\n{DATA[0]}\n'
    for m,s in itertools.product(GRID,DATA):
        for widths in ['0','6 12 3','8 -8 12','4 4 4','3 -5 -5','5','3 0 0','0 8','-9 10 5']:
            yield 'width',m,DATA.index(s),f'.mode {m}\n.width {widths}\n{s}\n'
        for opt in ['--align LCR','--align RLL','--align ccr','--align R','--widths 4,4,4','--widths 8,-8,12',
                    '--wrap 4','--wrap 12','--border off','--border on']:
            yield 'grid',m,DATA.index(s),f'.mode {m} {opt}\n{s}\n'
    for i,cmd in enumerate(['.headers','.header','.headers invalid','.headers 2','.headers 0','.headers true','.headers false','.headers no',
                            '.nullvalue','.nullvalue one two','.separator','.separator one two three','.mode xyz','.mode off',
                            '.mode column\n.width 6 8\n.width','.mode list\n.mode','.mode box\n.mode','.mode column\n.mode',
                            '.mode csv\n.mode','.mode tcl\n.mode','.mode quote\n.mode','.mode tabs\n.mode','.mode quote\n.nullvalue foo\n.mode list',
                            '.mode json\n.nullvalue foo\n.mode column','.mode csv\n.separator ";"\n.mode csv']):
        yield 'options','misc',i,f'{cmd}\n{DATA[0]}\n'


def run(exe,script,cwd):
    p=subprocess.run([exe,':memory:'],input=script.encode(),capture_output=True,timeout=10,cwd=cwd)
    return p.returncode,p.stdout,p.stderr


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=5)
    args=parser.parse_args()
    progs=[args.sqlite3.resolve(),args.bloodlite.resolve()]
    total=Counter()
    fail=Counter()
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as cwd:
        for group,mode,i,script in cases():
            if args.group and group not in args.group.split(','):
                continue
            total[group]+=1
            a,b=(run(exe,script,cwd) for exe in progs)
            if a!=b or a[0]<0 or b[0]<0:
                fail[group]+=1
                if fail[group]<=args.examples:
                    print('FAIL',group,mode,i,repr(script.split('SELECT')[0]),repr(a[1] or a[2])[:100],repr(b[1] or b[2])[:100])
    for key in total:
        print(f'{key} {total[key]-fail[key]}/{total[key]}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))

if __name__=='__main__':
    raise SystemExit(main())
