#!/usr/bin/env python3
"""Compare .width transcripts, including wrapped line boundaries and alignment."""
import argparse
from pathlib import Path
import random
import subprocess
import tempfile

FIXTURES=["abc defghi","a bcdefghijkl","ab cdefghijkl","abc defghijkl","abcd efghijkl","abcde fghijkl","abcdef ghijkl","abc def ghi jkl","abc  def ghijkl","abc     def ghij"," aaaaaaaa","'abcdefghi'","--abcdefghi","'ab'12345","x---abcdefg","b::cdefghij","abcdef[]hij","a::b::c::d::","ab_cd_ef_gh_","abc1def2ghi3","'αβγδεζηθι'",
'a bbbbb','a    bbbbb','a     bbbbb','a        bbb','a  b  c  d  ',' xxxxxx','  xxxxxx','abc   ','abc  -x','a\tb','\tabc','abc\td','a\tb\tc','abc def-ghjk','ab-cd efghij','abc-d-efghi','ab/c d/efghij','a-----bcde','a你好foobar','-你好abcde','-1234567','ab£fg1234','A$dollarf','a#example','b_cdefghi','a.234567890','a21.2345678','a🐸bcde','abc🎵abcdef','foo é bar','東東東東東','한글 sample','ab\ncdefg','   leading','ends in space ','foo / bar-baz','mail@test.ng','2020-03-04 12:45:06']

def generated():
    rand=random.Random(9260)
    for alphabet in ['\tabcdefgh -_$ +',' abcde1234-_=[]:.','abあえか🥲😃界安çßAB-_ ']:
        for _ in range(125):
            yield ''.join(rand.choices(alphabet,k=rand.randrange(2,30)))


def cases():
    for label,seq in [('fixed',FIXTURES),('seeded',list(generated()))]:
        rows=','.join("('"+s.replace("'","''")+"')" for s in seq)
        for width in range(2,14):
            for setting in ['on','off']:
                script=(f'.mode box --wordwrap {setting}\n.headers off\n.width -{width}\n'
                        f'VALUES {rows};\n')
                yield f'{label} width {width}, wordwrap {setting}',len(seq),script
    for head in ['on','off']:
        for statement in ["SELECT 'xyz' AS 東;","SELECT 'a東b' AS col;",
                          "SELECT 'xyz' AS col UNION ALL SELECT '東';","SELECT 'é🏁' AS cn;"]:
            yield f'wrap 1 title {head}, {statement}',1,f'.mode box --wrap 1 --title {head}\n{statement}\n'


    for mode in ['box','column','table','markdown','qbox']:
        for expr in ["x'FFFE43444546474849'","CAST(x'FFFE43444546474849' AS TEXT)"]:
            for width in [3,4]:
                script=(f'.mode {mode}\n.width {width}\n'
                        f"SELECT {expr} AS b UNION ALL SELECT x'41424344';\n")
                yield f'raw {mode} width {width}, {expr}',2,script


def execute(exe,script,cwd):
    proc=subprocess.run([exe,':memory:'],input=script.encode(),capture_output=True,timeout=10,cwd=cwd)
    return proc.returncode,proc.stdout,proc.stderr


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    args=parser.parse_args()
    progs=[args.sqlite3.resolve(),args.bloodlite.resolve()]
    total=fail=values=0
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as cwd:
        for name,n,script in cases():
            a,b=[execute(exe,script,cwd) for exe in progs]
            total+=1
            values+=n
            if a!=b or a[0]!=0:
                fail+=1
                pos=next((i for i,(x,y) in enumerate(zip(a[1],b[1])) if x!=y),min(len(a[1]),len(b[1])))
                print('FAIL',name,'offset',pos,a[1][pos:pos+24],b[1][pos:pos+24],a[2][:100],b[2][:100])
    print(f'{total-fail} passed, {fail} failed, {values} input values')
    return int(bool(fail))


if __name__=='__main__':
    raise SystemExit(main())
