#!/usr/bin/env python3
"""Compare deterministic type conversions and storage class behavior with SQLite."""
import argparse
import collections
import itertools
from pathlib import Path
import random
import subprocess
import tempfile


def literal(s):
    return "'" + s.replace("'", "''") + "'"


def nums():
    # Both sides of the binary64 normal/subnormal boundaries and decimal
    # carries, with varying mantissa lengths to catch double rounding.
    g = random.Random(261226)
    for exp in range(-330, 311):
        for m in ['1', '9.999999999999999', '1.0000000000000001', '1.001', '5.00000000000000001']:
            yield m + "e" + str(exp)
        for size in [11, 16, 19, 30]:
            digits = str(g.randrange(10**size, 10**(size+1)))
            yield digits[0]+'.'+digits[1:]+'e'+str(exp)
    for x in [2**31, 2**51, 2**52, 2**53, 2**63, 2**64]:
        for d in range(-3,4):
            yield str(x+d)
            yield str(-x-d)


def strings():
    yield from ['', ' ', ' 012 ', '000000000000000000000000000000001', '+12',
                '123e2', '1e-', '1e+abc', '.1', '1.', '.1234e-2', '1..3', '14e7.1',
                '+', '-', '.', '0x10', '1_024', 'abc', '3x', '9.5x','-1.0x', '+.1z',
                '1e3000', '1.2e-9999', '-123e999', 'NaN', 'Inf', 'infinity', '０１',
                '12 34', '\t42\t', '\u00a042', '\u300012', '1\u2007', ' .e5', '-.9z',
                '3.0e+5', '+1e-2', '-0.0', '0e+1','-0','-0.00abc', '007a', '9'*200]
    for v in [2**31,2**51,2**52,2**53,2**63,2**64]:
        for d in range(-2,3):
            for sign in [1,-1]:
                n=str(sign*(v+d))
                yield n
                yield n+".0"


def extreme_samples():
    g=random.Random(826)
    for _ in range(30000):
        exponent=g.randint(-324,308)
        digits=g.randint(1,35)
        n=str(g.randrange(10**(digits-1),10**digits))
        yield n[0]+'.'+n[1:]+'e'+str(exponent)


def byte_samples():
    g=random.Random(826)
    for _ in range(260):
        raw=bytes(g.randrange(256) for _ in range(g.randint(1,8))).hex()
        yield f"cast(x'{raw}' as text)"
    for i in range(32,90):
        yield f'char({i},0,65)'
    yield from ["x'123456'","x'FF8000'","x'618062'","x'808041'"]


def probes():
    for value in extreme_samples():
        yield 'extremes',value
    for value in byte_samples():
        for template in ['hex(@)','hex(substr(@,1,1))','hex(substr(@,-1))','hex(substr(@,2,1))',
                         'unicode(@)','length(@)','octet_length(@)','hex(upper(@))','hex(lower(@))',
                         'hex(trim(@))','hex(quote(@))','hex(unistr_quote(@))',
                         'hex(replace(@,char(0),char(65)))','hex(replace(@,char(65),char(0)))',
                         'instr(@,char(0))','quote(sign(@))','typeof(@+0)',"hex(printf('%s',@))",
                         "hex(printf('%c',@))","hex(printf('%!.2s',@))","quote(@ like '_')",
                         "quote(@ glob '??')"]:
            yield 'rawtext',template.replace('@',value)
    ns = list(nums())
    for x in ns:
        yield 'numbers', f"quote({x})"
    for x in ns[::3]:
        yield 'roundtrip', f"quote(cast(cast({x} as text) as real))"
    for x in ns[::47]:
        for fmt in ['%.15g','%!.17g','%!.26g','%+12.4e','%.12f','%!.20f']:
            yield 'printf',f"printf('{fmt}',{x})"
    for x in ns[::71]:
        for digits in [0,2,12,16,19,25,30,31,100]:
            yield 'round',f'quote(round({x},{digits}))'
    for s in strings():
        v=literal(s)
        for kind in ['int','real','numeric','float','blob','text','decimal(10,2)']:
            yield 'cast', f'quote(cast({v} as {kind}))'
        for op in ['+0','*1','&3','%7','IS TRUE','IS FALSE']:
            yield 'operator', f'quote({v} {op})'
        for fn in ['round','sign','abs','length']:
            yield 'func',f'quote({fn}({v}))'
    bs=['','00','00FF','FF00','FF80','C0A1','F7FFFFFF','FF0061','610062','3030','20313320','C3A4',
        'F09F90B8','F09F90B800','80','C1','FFFE','EFBFBE','EFBFBF','FEFF','EDA080','E08080',
        '20416120','312E3565','312E356533','3030784646','3132FF','FF616263','804180','418042']
    for b in bs:
        for v in [f"x'{b}'", f"cast(x'{b}' as text)"]:
            for f in ['length(@)','octet_length(@)','hex(@)','unicode(@)','quote(cast(@ as int))',
                      'quote(cast(@ as numeric))','quote(cast(@ as real))','hex(substr(@,1,1))',
                      'hex(substr(@,2,1))','hex(substr(@,-1))','hex(upper(@))','hex(lower(@))',
                      'hex(quote(@))','hex(cast(@ as blob))','hex(trim(@))','hex(concat(@,@))',
                      'hex(unistr_quote(@))','hex(replace(@,char(0),char(95)))',
                      'quote(sign(@))','quote(@+0)',"hex(printf('%s',@))"]:
                yield 'bytes',f.replace('@',v)
    for arg in ['NULL',"''","'é🐸'","'🐸abc'","x'FF8041'","x'618062'","x'270A5C3F'","x'27005C3F'","x'8041'"]:
        for fmt in ['%c','%.3c','%05c','%05.2s','%.2s','%.2q','%.2Q','%.2w','%!.2s','%#q','%#Q','%w','%s','%5.1s']:
            yield 'printfbytes', f"hex(printf('{fmt}',{arg}))"
    for cp in [0,1,8,9,10,13,31,32,39,92,127,128,255,2047,2048,55295,55296,56319,56320,57343,
               57344,65533,65534,65535,65536,1114111,1114112,2147483648,-1]:
        for f in ['hex(@)','unicode(@)','length(@)','octet_length(@)','hex(quote(@))','hex(unistr_quote(@))']:
            yield 'unicode', f.replace('@',f'char({cp})')
    for lhs,rhs in itertools.product(["1","1.0","'1'","'01'","cast('1' as text)","cast('1' as int)",
                                      "null","x'31'","'a' COLLATE nocase","'A' COLLATE rtrim",
                                      "char(97,0,66)","char(65,0,99) COLLATE nocase"],repeat=2):
        for op in ['=','is','<','>=','is not distinct from']:
            yield 'compare', f'quote({lhs} {op} {rhs})'
        yield 'nullif',f'hex(nullif({lhs},{rhs}))'


def execute(exe, sql):
    result = subprocess.run([str(exe.resolve()), ':memory:', sql], capture_output=True, timeout=15)
    return result.returncode,result.stdout,result.stderr


def stored_cases():
    values = [literal(v) for v in strings()]
    values += ['NULL', 'true', 'false', '1', '-1', '1.0', '-0.0', '0.0',
               '1.3e-309', '9223372036854775807', '-9223372036854775808',
               '-9223372036854775808.0', '-9223372036854775809', '123456789012345678e4',
               "x'3132'", "x'FF80'", "char(48,0,49)", "char(49,0,0)", "char(0,49)",
               "char(65,0,66)", "cast(x'3132FF' as text)"]
    for kind in ['INT','NUMERIC','TEXT','FLOAT','DOUBLE PRECISION','BLOB','','CLOB','STRING','ANY']:
        for start in range(0,len(values),40):
            group=values[start:start+40]
            sql=f'CREATE TABLE t(v {kind}); INSERT INTO t VALUES '
            sql+=','.join('('+v+')' for v in group)+';'
            yield kind,start,sql


def check_storage(args, total, fails, examples):
    query = ("SELECT typeof(v),hex(v),hex(quote(v)),v=1,v='1',v IS 1,"
             "hex(v+0),sign(v),length(v),octet_length(v) FROM t ORDER BY rowid;")
    with tempfile.TemporaryDirectory() as td:
        for i,(kind,offset,sql) in enumerate(stored_cases()):
            results=[]
            for j,exe in enumerate([args.sqlite3,args.bloodlite]):
                path=Path(td)/f'table{i}_{j}.db'
                def call(statement):
                    result=subprocess.run([str(exe.resolve()),str(path),statement],
                                          capture_output=True, timeout=15)
                    return result.returncode,result.stdout,result.stderr
                created=call(sql+query)
                image=path.read_bytes() if path.exists() else b''
                reopened=call(query)
                results.append((created,image,reopened))
            for key,x,y in zip(['storage','image','reopen'],*results):
                total[key]+=1
                if x!=y or not x or (key!='image' and x[0]!=0):
                    fails[key]+=1
                    if len(examples[key])<args.examples:
                        if key=='image':
                            diff=next((k for k,(a,b) in enumerate(zip(x,y)) if a!=b),min(len(x),len(y)))
                            x,y=(diff,x[diff:diff+12]),(diff,y[diff:diff+12])
                        examples[key].append((f'{kind} row {offset}',x,y))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3', type=Path)
    parser.add_argument('bloodlite', type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples', type=int, default=4)
    args = parser.parse_args()
    fails=collections.Counter()
    total=collections.Counter()
    examples=collections.defaultdict(list)
    for name, cases in itertools.groupby(probes(), key=lambda p:p[0]):
        if args.group and name not in args.group.split(','):
            continue
        tests=[expr for _,expr in cases]
        for j in range(0,len(tests),48):
            fields=tests[j:j+48]
            sql='SELECT '+','.join(fields)+';'
            a,b=execute(args.sqlite3,sql),execute(args.bloodlite,sql)
            total[name]+=len(fields)
            if a==b and a[0]==0:
                continue
            xs,ys=(result[1].removesuffix(b'\n').split(b'|') for result in (a,b))
            if a[0] or b[0] or len(xs)!=len(fields) or len(ys)!=len(fields):
                for f in fields:
                    x=execute(args.sqlite3,'SELECT '+f+';')
                    y=execute(args.bloodlite,'SELECT '+f+';')
                    if x!=y or x[0]!=0:
                        fails[name]+=1
                        if len(examples[name])<args.examples:
                            examples[name].append((f,x,y))
            else:
                for f,x,y in zip(fields,xs,ys):
                    if x!=y:
                        fails[name]+=1
                        if len(examples[name])<args.examples:
                            examples[name].append((f,x,y))
    if not args.group or 'storage' in args.group.split(','):
        check_storage(args,total,fails,examples)
    for name,count in total.items():
        print(f'{name} {count-fails[name]}/{count}')
        for f,x,y in examples[name]:
            print('FAIL',f,repr(x)[:125],repr(y)[:125])
    print(f'{total.total()-fails.total()} passed, {fails.total()} failed')
    return int(bool(fails.total()))


if __name__ == '__main__':
    raise SystemExit(main())
