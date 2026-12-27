#!/usr/bin/env python3
"""Compare deterministic scalar and aggregate families using separate CLI processes only."""
import argparse
from collections import Counter
import itertools
from pathlib import Path
import random
import struct
import subprocess


def q(s):
    return "'" + s.replace("'", "''") + "'"


def blob(b):
    return "x'"+b.hex()+"'"


def cases():
    seeds=random.Random(9260)
    core=['NULL','0','1','-1','1.0','-0.0','1.5','0.1','1.0/3','3.141592653589793','-1234567.89',
          '9223372036854775807','-9223372036854775808','1e20','1e-10','1e500','-1e500','5e-324',
          '2.2250738585072014e-308','1.7976931348623157e308',"'x'","'123'","'1.5'","x'4142'","x'3ff0000000000000'"]
    for i in [*range(19),30,31,32,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,100,107,108,109,127,128,129,255,256,257,511]:
        for raw in [bytes(i),bytes([255])*i,bytes(seeds.randrange(256) for _ in range(i))]:
            x=blob(raw)
            for func in ['base64','base85']:
                yield 'encode', func+'('+x+')'
                yield 'decode', f'{func}({func}({x}))'
            yield 'decode', f'is_base85(base85({x}))'
    texts=['','AA','foo','A:A_','QQ==','A=B=C=','Q U J D','ab^!~','xxy#zz','!!!!','#####','!@#$%','😀','A','AB','ABC',
           'ABCD','ABCDE','A:BC','ABC:D','AB:CD','A:B:C:D','::ABCD','A!BCDE','AB!CDE','ABC!DE','ABCD!EF','ABC!DEF',
           'AB ! CD','AB-CD_','AA=AA=','QQ==ZA==','====','==AB','A=B=C=','A==B','==ABC==','AA==AA==','AAAA=AAAA',
           'AAAA  AAA','A\tB\nC\rD','A\vB\fCD','','+///','Q😀Q==','=AAB','A=AB','AA=B','A=B=','A==B','==AB','=ABC',
           'Z=BC','ZA=C','ZA==ZQ','XQ===ZQ==','ZQ==ZQ','ZQ=ZQ','ZQZ==ZQ','AAA===AAA','ZQ==\nZQ==','a=bcde','A===',
           'AAA=13','AB\nCD','   QQ==','=:qq',':AB:AB','::AA','A A']
    for x in [*map(q,texts),*(f"'QU'||char({n})||'JD'" for n in range(256))]:
        for fn in ['base64','base85','is_base85']:
            yield 'decode_input',f'{fn}({x})'
    for fn in ['base64','base85','is_base85']:
        for x in ['1','-1.0','NULL','zeroblob(3)']:
            yield 'codec_errors',f'{fn}({x})'
    for x in core:
        for fn in ['ieee754','ieee754_mantissa','ieee754_exponent','ieee754_to_blob','ieee754_from_blob','ieee754_to_int','ieee754_from_int']:
            yield 'ieee',f'{fn}({x})'
        for delta in [-32,-1,0,1,16,'NULL']:
            yield 'ieee',f'ieee754_inc({x},{delta})'
    for i in list(range(0,65))+[0x8000000000000000,0x7ff0000000000000,0x7ff8000000000000,0xfff0000000000000]+[seeds.getrandbits(64) for _ in range(260)]:
        x=blob(i.to_bytes(8,'big'))
        v=f'ieee754_from_blob({x})'
        n=struct.unpack('>q',i.to_bytes(8,'big'))[0]
        yield 'bits', f'ieee754({x})'
        yield 'bits', v
        yield 'bits', f'ieee754_to_blob({v})'
        yield 'bits', f'ieee754_to_int({v})'
        yield 'bits', f'ieee754_from_int({n})'
        yield 'bits', f'ieee754_to_blob(ieee754(ieee754_mantissa({x}),ieee754_exponent({x})))'
    for m in ['1','-1','-9','0','2','3','11','471','1.5','null','9223372036854775807']:
        for exp in [-3000,-1099,-1076,-1075,-1074,-1073,-1023,-1022,-75,-2,-1,0,1,2,63,998,1023,1024,1200]:
            yield 'build', f'ieee754_to_blob(ieee754({m},{exp}))'
    dd=['.','-','00','-0','-0.000','1.000','+001.2300','3.2e2','1e-3','1.000E-9','1e+4','+000.01000',
        '-00021.020','1.23abc4',' a. 11 2.3x','1e-2abc3','NaN','Inf','-0.01e+3',' 3,141.59','0x100','1e','1e-',
        '0.00500','-0.4','-0.5','2.50','9.95','999.500','0009.9999','127.50','1.25','-.99','12.345678901234567890']
    decimals=core+list(map(q,dd))
    for x in decimals:
        for func in ['decimal','decimal_exp']:
            yield 'dec',f'{func}({x})'
            for n in [0,1,2,3,7,17,26,34,'null']:
                yield 'dec',f'{func}({x},{n})'
        for n in [None,-1,0,1,2,3,7,17,26,34,60,351,'null']:
            yield 'native_float',f'dtostr({x}'+(f',{n}' if n is not None else '')+')'
        yield 'native_float',f'strtod({x})'
        yield 'native_float',f'dualrep({x})'
    for e in [0,1,-1,2,-2,3,-3,-9,10,20,50,-50,60,-60,128,-128,512,-512,1024,-1074,2048,'null',"'123'",'1.5']:
        yield 'powers',f'decimal_pow2({e})'
    for i in range(150):
        f=seeds.uniform(-1,1)*10.0**seeds.randrange(-307,308)
        yield 'finite',f'decimal({f!r})'
        yield 'finite',f'decimal_exp({f!r})'
        yield 'finite',f'dtostr({f!r})'
    # Binary-to-decimal completion retains scale differently for integer,
    # REAL, text and raw IEEE-754 representations of the same quantity.
    real_cases=[10.0**i for i in range(-4,24)]+[
        -1000.0,102040.0,10000000.5,1000000000.25,1000000000000.125,1000000000000.0625,
        1000000000000.75,10000000000.125,99.999,999.999,0.0,10000000.999,99999999999.5,1.5e17]
    for f in real_cases:
        for x in [repr(f),blob(struct.pack('>d',f))]:
            for n in [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,23,24,25,26,34,40,43,51,60,62,70,90]:
                yield 'exp_precision',f'decimal_exp({x},{n})'
    for x in ['1000',"'1000'",*map(q,["1000.000", "00001.2300","1000e-1","1000e-2","1000e-3","1000e-4","1000e-5",
                                "1.000e-1","1.000e-2","1.000e-3","0.1000e-1","0.01000e-1","0.1000e1","0.0001000e2",
                                "0.001000e3","1.000e2","99.999","000.99999","-000.0099999","0.99999e-1","999999e-7"])]:
        for n in range(1,11):
            yield 'exp_text',f'decimal_exp({x},{n})'
    extra=random.Random(9261)
    for i in range(220):
        digits=extra.randrange(1,10**8)
        f=extra.choice([-1.0,1.0])*float(digits*10**extra.randrange(1,17))
        for places in [3,6,9,12,17,26,34,60,90,120]:
            yield 'exp_integer_real',f'decimal_exp({f!r},{places})'
        s=extra.choice(['','-','+'])+'0.'+'0'*extra.randrange(6)+str(digits)+'00000e'+str(extra.randrange(-12,13))
        for places in [3,9,12,14,17,26]:
            yield 'exp_shifted_text',f'decimal_exp({q(s)},{places})'
    pairs=[(a,b) for a,b in itertools.product(decimals[::4],decimals[::5])]
    def draw():
        digits=str(seeds.getrandbits(seeds.randrange(2,384)))
        dot=seeds.randrange(len(digits)+1)
        return q(seeds.choice(['','-'])+digits[:dot]+'.'+digits[dot:]+'e'+str(seeds.randrange(-20,21)))
    pairs+=[(draw(),draw()) for _ in range(280)]
    for a,b in pairs:
        for fn in ['decimal_cmp','decimal_add','decimal_mul','decimal_sub']:
            yield 'arithmetic',f'{fn}({a},{b})'
    for rows in [['NULL'],['1','NULL'],['1','2.0'],['0.1','0.2'],["'1.50'","'2.20'"],core[:10],decimals[::5],["x'3ff0000000000000'"]]:
        vals=','.join('('+x+')' for x in rows)
        for group in ['decimal_sum(column1)','decimal_sum(distinct column1)','decimal_sum(column1) filter(where column1 IS NOT NULL)',
                      'decimal_sum(column1) over (order by column1 rows between 2 preceding and current row)']:
            yield 'rows',f'SELECT {group} FROM (VALUES {vals});'
    trigger='CREATE TRIGGER t AFTER INSERT ON a BEGIN SELECT 1'
    samples=["", " ", "\r\n", ";  ", "select 1 --comment","--", "--foo\n","/*","/*/","/**/","select /*ok*/  ","select --xyz\n",
             "select 'x","select [x","select [a]]","select \"x","select "+chr(96)+"x","select ('abc''d","select x'1",
             "select (1","select (1 + (2","select ( ( 'x' )","select $abc(def","a; --hi\nx","a; /*hi*/ ","--a\n    ", "-- hi\r",
             "a;/**/; ", "a;;b   ", "a /* hi*","CREATE TABLE a(b)","CREATE TABLE a(b);","abc; def", "abc;  ;", "abc  ;--x",
             "abc   ","abc --x","abc /*", "'a", "'a'", '"a', '"a"', "[str", "[str]", "(", "-- hi","/*", "x; --hi","(;", "SELECT (a;abc",
             "x; --abc\n select 2", "select x; create trigger t; end; select 4", "CREATE TEMP TRIGGER t", "Explain create trigger t;",
             trigger,trigger+';',trigger+'; --hi',trigger+'; END',trigger+'; END;',trigger+'; END; select 2;',trigger+'; select (']
    for arg in ['NULL','1','-1.0',"x'4142'","x'FF'","x'610062'",*map(q,samples)]:
        yield 'completion',f'shell_complete_sql({arg})'
        for flags in [0,1,2,3,4,5,8,9,10,11,15,16,-1,'null']:
            yield 'completion',f'shell_complete_sql({arg},{flags})'
    for create in ['CREATE TABLE t(a)','create table t(a)',' CREATE TABLE t(a)','CREATE  TABLE t(a)','CREATE INDEX x ON t(a);',
                   'CREATE UNIQUE INDEX x ON t(a);','CREATE TEMP TABLE t(a)','CREATE TABLE IF NOT EXISTS t(a)',
                   'CREATE VIRTUAL TABLE t USING module',trigger+'; END;','CREATE TABLE t(a); select 1;','CREATE TABLE t(a',
                   'CREATE VIEW v AS SELECT 1','CREATE TABLE t(a) --foo','CREATE TABLE t(a);  ','SELECT 1;']:
        for schema in ['NULL','1',*map(q,['temp','main','aux','abc x','ë','foo"bar','select','table','__',''])]:
            yield 'schema_text',f'shell_add_schema({q(create)},{schema},1)'
    for data in [b'\0',b'\0A',b'\0A\0',b'A\0A',b'AB\0CD',b'AB\xffCD',b'AB\xfeCD',b'AB\x80CD',b'AB\xff\x80CD',b'\xffAb\xff',
                 b'\xff ',b'AB\xc2\xa0CD',b'AB\xc2CD',b'AB\xa0CD',b'A \0A ',b'\0  \0 ',b'  a  ',b'\xc2\xa0A\xc2\xa0']:
        for mask in [b'\0',b'A\0',b'\0A',b'\xff',b'\xfe',b'\xff\x80',b' \0A',b'\0 ',b'\xc2\xa0',b'\xc2',b'\xa0',b' ',b'']:
            s='cast('+blob(data)+' as text)'
            for arg in [blob(mask),'cast('+blob(mask)+' as text)']:
                yield 'raw_unhex',f'unhex({s},{arg})'
                for f in ['trim','ltrim','rtrim']:
                    yield 'raw_trim',f'hex({f}({s},{arg}))'
    for n in [*range(-3,260),0xd7ff,0xd800,0xdaaa,0xdfff,0xe000,0xfffe,0xffff,0x10000,0x10ffff,0x110000,0xffffffff,0x80000000]:
        for f in ['hex','unicode','length','octet_length']:
            yield 'codes',f'{f}(char({n}))'
        if n>=0:
            s=q(f'\\U{n:08X}')
            yield 'codes',f'hex(unistr({s}))'
    escapes=['\\1','\\','\\u123','\\g','\\u123Z','\\+ffffff','\\FFFF','\\ud800\\udc00','\\\\','\\x00','\\0000','abc\\U00000023ß']
    texts=core+list(map(q,escapes))
    for raw in [b'\0',b'\x80',b'abc\0d',b'\xff\\0041',b'\\0041\0\\0042',b'\x00\\1234',b'\xff\x80',b'\xc0\x80',b'\\0041\0\\',b'00\012',b'1\x002']:
        texts+=[blob(raw),'cast('+blob(raw)+' as text)']
    for x in texts:
        for f in ['strdup','unistr']:
            yield 'copy',f'typeof({f}({x}))'
            yield 'copy',f'hex({f}({x}))'
        for f in ['sign','unhex','unistr_quote','lsmode']:
            yield 'text',f'{f}({x})'
    for mode in range(16):
        for bits in [0o000,0o444,0o555,0o664,0o755,0o777,0o2777,0o4777,0o7777]:
            yield 'text',f'lsmode({(mode<<12)|bits})'
    for fn,argc in [('shell_complete_sql',2),('shell_add_schema',3),('strdup',1),('lsmode',1),('unistr',1),('base64',1),('base85',1),('is_base85',1),('ieee754',2),('ieee754_inc',2),('decimal',2),
                    ('decimal_exp',2),('decimal_add',2),('decimal_sub',2),('decimal_cmp',2),('decimal_mul',2),
                    ('decimal_sum',1),('decimal_pow2',1),('dtostr',2),('strtod',1),('dualrep',1)]:
        for n in [0,argc+1]:
            yield 'arity',fn+'('+','.join(['1']*n)+')'
    for fn in ['sqrt','round','sin','cos','exp','atan','floor','ceil','pi','log','trunc','pow']:
        yield 'math_profile',fn+'(1)'

def execute(exe,sql):
    r=subprocess.run([exe,'-quote',':memory:',sql],capture_output=True,timeout=10)
    return r.returncode,r.stdout,r.stderr


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples',type=int,default=5)
    args=parser.parse_args()
    programs=[x.resolve() for x in [args.sqlite3,args.bloodlite]]
    total=Counter()
    fail=Counter()
    def compare(group,items):
        sql=items[0] if group=='rows' else 'SELECT '+','.join(items)+';'
        a,b=[execute(exe,sql) for exe in programs]
        if len(items)>1 and (a!=b or a[0]!=0):
            mid=len(items)//2
            compare(group,items[:mid])
            compare(group,items[mid:])
            return
        total[group]+=len(items)
        if a!=b or a[0]<0 or b[0]<0:
            fail[group]+=len(items)
            if fail[group]<=args.examples:
                print('FAIL',items[0][:130],repr(a[1] or a[2])[:155],repr(b[1] or b[2])[:155],flush=True)
    for name,group_items in itertools.groupby(sorted(cases(),key=lambda t:t[0]),key=lambda t:t[0]):
        if args.group and name not in args.group.split(','):
            continue
        tests=[expr for _,expr in group_items]
        batch=1 if name=='rows' else 24
        for j in range(0,len(tests),batch):
            compare(name,tests[j:j+batch])
    for name in total:
        print(f'{name} {total[name]-fail[name]}/{total[name]}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
