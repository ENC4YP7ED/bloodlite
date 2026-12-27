#!/usr/bin/env python3
"""Run deterministic JSON scalar, binary, malformed and rowset probes against two CLI executables."""
import argparse
from collections import Counter
import itertools
from pathlib import Path
import subprocess


def q(s):
    if s is None:
        return 'NULL'
    return "'" + s.replace("'", "''") + "'"


def scalar_cases():
    docs = [
        '0', '-0', 'true','false','null','"foo"','"foo \\" bar"','"\\u0000tail"','"\\ud83c\\udfb5"',
        '[]','{}','[1,2.0e-02,"three",null,true,false,[],{}]',
        '{"x":1,"x":2,"y":[{},[],[1,2],null],"k":{"k":"v"}}',
        '{"a\\u0020b":1,"a.b":3,"[]":4,"":5,"é💚":-1.000e2}',
        '{"\\u2603":"\\u2603","foo\\/bar":"☃","a\\\"b":"👍"}',
        '0e+40','123456789012345678901234567890','9223372036854775808','-9223372036854775809','1e400','-1e500',
        '   [   1,   2  ,  3   ]   ', '{"e":"\\b\\f\\n\\r\\t\\/\\\\\\""}',
        '"'+('a'*11)+'"','"'+('b'*12)+'"','"'+('☃'*85)+'"','"'+('🚀'*64)+'"',
        '{foo:1,Bar42:2,lo_ng:3, $b:4,}', "{'x': 'she \"said\"', 'y': 'a\\'b'}",
        '// prefix\n[1,2,/* tail */]', '{é:1,👍:2,中文:3}', '[+.1,-.20,+1.,2.e1,0xF,-0x80,+0x010,Infinity,NaN]',
        '[INF,inf,+Inf,-Inf,Infinity,+Infinity,-INFINITY,sNaN,qnan,NaN]', '{a:"\\x41",b:"\\v",c:"\\0"}',
        '{"a":"a\tb","b":"a\nb"}', '{a:1, /* text */ b:[.1,2.,3.0,],}',
        '0xffffffffffffffff','-0x8000000000000000','0x10000000000000000','-0x10000000000000000',
        "'\\x0A'", "'\\u0AcF'", '"\\ud800"', '"\\udc00"', '"\\ud800\\u0000"', "'\\a'", "'\\0a'",
        "'a\\\nb'", "'a\\\r\nb'", "'a\\\u2028b'", '\u00a0{"ok":1}\u00a0','\ufeff[1,2]',
        '{"\\x41":"\\x41","\\x62":3}',"{'a\"b':1}", '{"x\\u002ey":4}', '{"\\ud800":1}', '{"abc\\u0000xyz":2}',
    ]
    for s in ['1e400','-1e400','9.0e+999','-9.0e+999']:
        yield 'nonfinite',s
        yield 'nonfinite',f"json_array({s})"
        yield 'nonfinite',f"json_quote({s})"
    for s in docs:
        v=q(s)
        for fn in ['json','jsonb','json_type','json_array_length','json_error_position','json_valid','json_pretty']:
            yield 'parse',f'{fn}({v})'
        for flags in [1,2,4,5,6,8,10,12,15]:
            yield 'validate',f'json_valid({v},{flags})'
        for indent in ["''","NULL","'  '","char(9)","2"]:
            yield 'pretty',f'json_pretty({v},{indent})'
        for fn in ['json','jsonb','json_type','json_array_length','json_error_position','json_valid','json_pretty']:
            yield 'binary',f'{fn}(jsonb({v}))'
        for flags in [1,2,4,8,10,12]:
            yield 'binary',f'json_valid(jsonb({v}),{flags})'
        for fn in ['json_extract','jsonb_extract']:
            for inp in [v, f'jsonb({v})']:
                yield 'extract',f"{fn}({inp},'$')"
                yield 'extract',f"{fn}({inp},'$','$[0]','$.a')"
    for s in ['',' ', 'nullx','nul','True','false0','+true','-NaN','0x','0xg','+','-','.','+.','01','-01','00.1',
              '2e','2e-','[','[[','[]x','[1 2]','[,1]','[1,,2]','[1,]','[1,,]','{','{ ','{x','{x:','{x: }','{x 1}',
              '{x:1,','{1:2}','{"x":1]','{x:1 y:2}','{"☃": }','{"élève":1,"b":}','""x','"','"abc','"x\\',
              '"\\y"','"\\uZ1"','"\\xzz"','"\\01"','[1]/*','//comment','/* abc */','/*x','\u2000[1]\u2003','-Infinityxxx']:
        for expr in ['json_error_position({})','json_valid({})','json_valid({},2)','json_valid({},15)','json({})']:
            yield 'malformed',expr.format(q(s))
    for raw in ['','00','01','02','03','04','05','06','07','08','09','0a','0b','0c','0d','0f','10','1000','1100','1200',
                '1300','1331','1330','132e','1332','133e','1432','1531','1631','1731','1831','1931','1a31',
                '1b00','1b0f','1b22','1c00','2c0700','2c0000','2b0300','2b1331','2bff00','2b0022','2c0707',
                '173f','1722','175c','17ff','18ff','1800','1910','1aff','273132','275c6e','285c7a','295c78',
                '233031','232d30','243078','253131','25312e','26312e','332d3132','33312e30','34307866',
                'cb00','cc00','cb0100','cb0111','cb0500','cbff','db000100','fb000000000000000100',
                '5b315d','7b7d','313233','33343536','ff','deadbeef','ff000000','f00f','7b2278223a317d']:
        v=f"x'{raw}'"
        for flags in [1,2,4,5,6,8,9,10,12,15]:
            yield 'blob_flags',f'json_valid({v},{flags})'
        for fn in ['json_error_position','json','jsonb','json_type','json_array_length']:
            yield 'blob_decode',f'{fn}({v})'
    for sql in ['null','1','-1','1.25','1.0/3','1.0e999','-1.0e999',"''","'a'","'a\"b'","'\\'","'/'","'ä☃'",
                'char(0)','char(8,9,10,11,12,13,31)','char(1,2,3)','char(34,39,92)',"'[1,2]'", "json('[1,2]')",
                "jsonb('[1,2]')","json('true')","jsonb('null')","x'4142'","x'5b315d'"]:
        for fn in ['json_array','jsonb_array','json_quote','json','jsonb','json_valid','json_error_position']:
            yield 'constructor',f'{fn}({sql})'
        for fn in ['json_object','jsonb_object']:
            yield 'constructor',f"{fn}('v',{sql})"
            yield 'constructor',f"{fn}({sql},'a')"
    objects=[
        '{"a":1,"b":[true,false,null,{},2],"x":{"y":[7]},"n":null,"a":2}',
        '[1,null,false,"str",[],{"k":"v"}]',
        '{"a.b":1,"":2,".":3,"[0]":4,"-1":5,"0":6,"a\\\"b":7,"a\\\\b":8,"🚀":9,"\\u0061":10,"x[1]":11}',
        '{}','[]','null','2'
    ]
    paths=['$','$.a','$.b','$.b[1]','$.b[#-1]','$.x.y[0]','$.n','$.none','$.a.b','$.x.z','$.a[2]',
           '$.b[#]','$.b[3].c','$.c[1].d','$.c[0].d','$.foo[0][#]','$[0]','$[1]','$[01]','$[6]','$[7]','$[1].x',
           '$[#]','$[#-0]','$[#-1]','$[#-6]','$[#-7]','$[#-1].k','$[4294967296]','$[999999999999999999999999999999]',
           '$."a.b"','$.""','$."."','$."[0]"','$.0','$.-1','$.a"b','$.a\\"b','$."a\\"b"','$."a\\\\b"',
           '$.a\\b','$.a\\\\b','$.🚀','$.\\u0061','$."\\u0061"','$."x[1]"','$. "a"', '$.a.b[0]']
    for obj in objects:
        v=q(obj)
        for path in paths:
            p=q(path)
            for fn in ['json_extract','jsonb_extract','json_type','json_array_length']:
                yield 'path',f'{fn}({v},{p})'
            for fn in ['json_set','json_insert','json_replace','json_array_insert','jsonb_set','jsonb_insert','jsonb_replace','jsonb_array_insert']:
                yield 'mutation',f"{fn}({v},{p},'x')"
            for fn in ['json_remove','jsonb_remove']:
                yield 'mutation',f"{fn}({v},{p})"
        for path in ['a','b','a.b','x.y[0]','[-1]','[0]','[#-1]','[1].k','0','-0','-1','00','+1','-x','🚀','','.','[abc]','a"b','a\\b','a\\"b','\\u0061','x[1]']:
            for op in ['->','->>']:
                yield 'arrow',f'{v}{op}{q(path)}'
        for path in ['', 'a','$.','$[','$a','$[0','$[-1]','$[abc]','$[#x]','$[#-]','$.missing[abc]','$.a[bad]',
                     '$.b[abc]','$.a.','$.a..x','$."abc','$."a"b','$."a\\q"','$."a".','$[0]x']:
            for fn in ['json_extract','json_remove','json_set']:
                yield 'badpath',f"{fn}({v},{q(path)}"+(",9" if fn=='json_set' else '')+")"
    for name in ['json_set','jsonb_set','json_array_insert','jsonb_array_insert','json_insert','jsonb_insert','json_replace','jsonb_replace']:
        for d in ['{"a":1}','[1,2,3]','{}','[]']:
            for changes in ["'$.a',null,'$.a.b',1","'$[1]',4,'$[2]',5","'$[0].a',2,'$[1].c',3","'$[#]',json('true'),'$[#]',json('[1]')",
                            "'$.x.a',1,'$.x.b',json('[]'),'$.x.b[#]',2","'$.a',1,'$.a',2","'$',json('[1,2]'),'$[1]',4",
                            "'$.k',NULL,'$.k',7","NULL,1","'$.a',jsonb('[1,2]')"]:
                yield 'chained',f'{name}({q(d)},{changes})'
    for k in range(24):
        doc=q('{"key":"'+'x'*k+'"}')
        for sql in ["'x'",'1','1.0','null',"json('true')","json('false')","json('[1]')","json('{}')","jsonb('[1,2]')","'hello world!!'"]:
            yield 'padding',f"jsonb_set({doc},'$.key',{sql})"
    for d in ['7abc','8abc','9abc','3123','3abc','3012','3-10','40x1','4123','5abc','51.0','51e2','6.01','61.0','31.0','31e1','31e+']:
        v=f"x'{d.encode().hex()}'"
        for flags in [1,2,4,8,15]:
            yield 'ambiguity',f'json_valid({v},{flags})'
        for fn in ['json','jsonb','json_type','json_error_position']:
            yield 'ambiguity',f'{fn}({v})'
    for v in ['NULL', "'null'", "'[]'", "'{}'", "'bad'", "jsonb('[]')", "x'03'"]:
        for flags in ['NULL','0','-1','1.5','2.1','15','16',"'3'","'x'"]:
            yield 'flags',f'json_valid({v},{flags})'
    for d in ['{"0":"zero","1":1,"1.0":2,"1.1":3}', '[1,2]', '1']:
        for p in ['0','0.0','1','1.0','-1','1.1','NULL',"'0'","'-1'","'1.0'"]:
            for op in ['->','->>']:
                yield 'typed_arrow',f'{q(d)}{op}{p}'
    for doc in objects+['{"a":1,"a":2,"b":{"z":3}}','{"a":1,"b":2}','{"x":{"y":2}}']:
        for patch in objects+['{"a":null}','{"a":null,"a":2}','{"a":2,"a":null}','{"x":{"y":null,"z":1}}','{"a":{"b":null}}','{"a":null,"b":null}']:
            for fn in ['json_patch','jsonb_patch']:
                yield 'patch',f'{fn}({q(doc)},{q(patch)})'


def table_cases():
    for obj, roots in [
        ('[1,2,{"a":[true,null]},[4,5]]',['$','$[0]','$[2]','$[2].a','$[#-1]','$[3][0]','$[5]']),
        ('{"a.b":{"v":[1,2]},"":{"foo":3},"x":{"n":null},"o":{},"l":[]}', ['$','$."a.b"','$."a.b".v','$.""','$.x.n','$.o','$.l']),
        ('{"a":1,"b":true,"x":[2,3],"🚀":false,"c":{},"d":null}', ['$','$.a','$.x','$.x[0]','$.🚀']),
        ('{"a_b":1,"x$":2,"foo1":3,"1a":4,"":5,"a\\nb":6,"a.b":7,"a\\\"b":8,"ç":9,"_":10}', ['$']),
        ("{x:0x42,y:+.5,z:'a\"b',list:[true,false,]}",['$','$.x','$.list']),
        ('"foo"',['$']),('123',['$']),('null',['$'])]:
        for root,fn,inp in itertools.product(roots,['json_each','json_tree','jsonb_each','jsonb_tree'],[q(obj),f'jsonb({q(obj)})']):
            yield 'rows',f'SELECT key,value,type,atom,id,parent,fullkey,path,root FROM {fn}({inp},{q(root)});'


    for k in range(1,11):
        doc=q('{"key":"'+'x'*k+'","siblings":[1,2],"tail":false}')
        for sql in ["'x'",'1','1.0','null',"json('true')","json('[]')","jsonb('[1,2]')"]:
            expr=f"jsonb_set({doc},'$.key',{sql})"
            for fn in ['json_tree','jsonb_each']:
                yield 'rows',f'SELECT key,value,type,atom,id,parent,fullkey,path,root FROM {fn}({expr});'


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
    for name,cases in itertools.groupby(itertools.chain(scalar_cases(),table_cases()),key=lambda t:t[0]):
        if args.group and name not in args.group.split(','):
            continue
        tests=[expr for _,expr in cases]
        batch=1 if name=='rows' else 24
        for j in range(0,len(tests),batch):
            compare(name,tests[j:j+batch])
    for name in total:
        print(f'{name} {total[name]-fail[name]}/{total[name]}')
    print(f'{total.total()-fail.total()} passed, {fail.total()} failed')
    return int(bool(fail.total()))


if __name__=='__main__':
    raise SystemExit(main())
