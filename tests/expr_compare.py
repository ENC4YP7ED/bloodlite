#!/usr/bin/env python3
"""Compare independent SQL expression cases against an explicitly supplied oracle."""
import argparse
from itertools import product
import random
import subprocess
from pathlib import Path

CASES = r"""
select abs(123),abs(-2),abs('12.3'),abs('foo'),abs(null),sign('nope'),sign('-7'),sign(0),sign(null);
select 1+2*3, 5/2, 5.0/2, 1/0, 5%2, -7.5%2.1, '12ab' + 1, '08' * 3, 'garbage'+5;
select 0x7fff, 0xffffffffffffffff, 1_234, 2.5e+02, .75, .5e2, 2., 4.e+4;
select -9223372036854775808,9223372036854775807+1, 9223372036854775808, -9223372036854775808/-1, 1e17, 1e18, 123456789012345.0;
select 1<<62,1<<63,1<<64,1<<-1,-1>>62,-1>>64, -1>>-1, 4&6, 8|2, ~1, ~null;
select 1.0/3, 1.2345678901234, 0.1+0.2, 1e-5, 1e-6, 1.0e-8, 1.e-4, 1e15, 1e16, .000000000123456;
select round(1.235,2),round(-1.5),round(4.5,-1),round(1.005,2),round(2.675,2),round(null);
select null and 0, null or 1, null and 1, null or 0, null is null, null is not null, null is true, null is not false, 1 is null, null isnull, null not null;
select 2 is true, 0 is false, 2 is not false, 2 is not true, null is distinct from 1, 1 is not distinct from 1, 5 is 1, 0 is false, '0abc' is false;
select 'a' in ('b',null), 3 not in (null,2), null in (),null not in (), 2 in (1,2,null),2 not in (1,2,3), 2 between 1 and 2, 2 not between 1 and 3;
select 1 between null and 0, 1 between 2 and null, 2 between 1 and null, 2 not between 3 and null, not 1=2 or 3!=4 and 0;
select case when 1 then 2 when 1 then 3 end,case 3 when 1 then 'a' when 3 then 'b' else 'c' end,case null when null then 'a' else 'b' end, iif(0,1,1,2,3),if(1,2);
select case when null then abs(-9223372036854775808) else 'ok' end, coalesce(null, 4, abs(-9223372036854775808)), ifnull(null,'a'), nullif('A' collate nocase, 'a');
select 'abc' like 'A%', 'a_b' like 'a!_b' escape '!', 'Ä' like 'ä', '😀' like '_', 'ab' like 'a%b', 'a%' like 'a!%' escape '!', 'bbb' glob '[ab]*','a' glob '[^b]','[' glob '[[]','9' glob '[0-9]';
select like('a%','abc'),glob('A*','abc'), 'a b' not like 'a_c','É🎵A' glob '??[A-J]', x'41' like 'a';
select 'A'='a' collate nocase,'a ' collate rtrim='a','é' collate nocase='É', 1='1',cast('1' as int)='1',cast('1' as text)=1, +cast('1' as text)=1;
select cast('123e+5' as int),cast('123e+5' as numeric),cast('123e+5' as real), cast('-2x' as real),cast('abc' as integer),cast('123.5' as numeric),cast(123.0 as numeric),cast(x'3132' as integer),cast(0x10 as text);
select cast('9223372036854775811' as integer),cast('-9223372036854775811' as int),cast(1e40 as int),quote(cast('foo' as blob)),cast(x'616263' as text);
select typeof(null), typeof(1.2),typeof(2),typeof(2 || 3),typeof(x'0a'),length(x'AB0F'),hex('é🐸'),quote(x'ABC0'),hex(null),quote(null);
select concat(null,42,'abc',1.0),concat_ws('-',1,null,'x',''), lower('ABCÆ'),upper('aä'),char(65,233,128512),unicode('💜'),length('é🩸'),octet_length('é🩸');
select trim(' abc '), ltrim('adda test','da'), rtrim(' test 2.20','0.'), replace('banana','na','N'), replace('hello','','abc'),instr('é𝄞abc','a'),instr('abc','q'),instr(x'3132',x'32');
select substr('abcdef',3),substr('abcdef',0,2),substr('abcdef',-2),substr('abcdef',-10,6),substr('abcdef',4,-2),substr('🩸𝄞é',2,1),hex(substr(x'FFEC75',-2,1));
select hex(unhex('aB:03',':')),unhex('G'),unhex('a:b',':'), hex(zeroblob(4)), hex(zeroblob(null)),quote('it''s here');
select max(1,2,3),min('a','B' collate nocase),max(2,null),max(1,2.1,'9'),min('xyz',0),length(1.0);
select ?1,?2,:a,@b,$c;
create table t(a integer,b text,c real);insert into t values ('123','123','123'); select '123'=a,b=123,123=b,b=c,c=b,typeof(c),typeof(a),typeof(b),a in ('123'), t.b, t.rowid from t;
select 'hi' like 'hi' escape 'ab';
select abs(-9223372036854775808);
select missing;
select nonexistent(42);
select substr('x');
select round();
select 1 where 1 in (1,2,3);
select printf('%03d,%a',12,3.14),printf('%q|%Q|%w','A''B','A''B','A"B'),printf('%p|%X|%#x|%#o|%#o|%#.0f|%!.0f',1234,79,79,33,0,2.1,2.1),printf('%d,%s,%q,%Q,%w,%f'),printf('%.3c','xy'),printf('%d|%s',1),printf('%nabc%s','q'),printf('%lld',555000000000),printf('%c',65), printf('x%s%',5);
select printf('%d %u %x %#x %X %o %i',-1,-1,-1,255,255,255,0),printf('%+08.3f',-4.126),format('%010d|%-7s|%04x|%.3s',-33,'hi',3,'abcdef');
select printf('%g|%G|%f|%e|%E|%.2f|%!.17g',1.25,1.3e-5,10,5.75,0.001,2.675,1.0/3);
select printf('%.*f',3,2.34567), printf('%*.*f',8,3,1.231),printf('%!5.3s','🩸🎵abc'),printf('%,d',23456789),format('%q/%Q/%w','it''s','it''s','"A"');
select typeof(printf('')), typeof(printf('%s',null)),typeof(printf(null)), printf('%+d|%x|%%|%Q|%q|%w',3,255,null,null,null);
select json('  [1 , 2.00, -0, 1e3, true, null, "q","\u0041" ]'), json_valid('{a:1}'),json_valid('{a:1}',2), json_object('a',1,'b',json('[1]')),json_quote(json('true')), json_quote(true), json_type('1.0'),json_extract('[true]', '$[0]');
select json_valid(null), json(null),json_array_length('{"a":1}'),json(1),json_quote(1), json('null') is null,json('1.2300') ->> '$',json('1.23e2') -> '$';
select json_extract('{"a":3,"b":[true,false,null,"abc"]}', '$.a','$.b[2]','$.b[0]','$.b[#-1]','$.z'), json_extract('[1,2,3]','$[#-2]'),json_array_length('{"x":[1,2]}','$.x');
select '{"x":[1,2,"hello",null]}' -> 'x' -> 2, '{"x":[1,2,"hello",null]}' -> 'x' ->> 2, '{"a":true}' ->> 'a', '[1,2,3]' -> -1;
select json_set('{"a":2,"c":[4,5]}', '$.a',3,'$.c[#]',6,'$.d.x',json('[true]')), json_remove('{"x":1,"a":[1,2]}','$.x','$.a[0]');
select json_insert('[1,2,3]','$[0]',0,'$[#]',4), json_replace('{"x":2}', '$.z',3,'$.x','z'),json_patch('{"x":{"a":1},"z":1}', '{"x":{"b":2},"z":null}');
select json_array('a',null,1,1.0,1.0/3,json_array(1),json_object('x',2)),json_quote('hello'),json_quote('🎵'),json_quote(json('{"a":1}'));
select json_pretty('{"a":1,"b":[1,{"c":2}]}','  '),json_type('{"a":1}','$.x'),json_type('[1.2]','$[0]');
select json('1.') ,json('+42'),json(' { a: 2, b: [3,], c: 0xFF, d: NaN, e: Infinity }'), json(1.0/3),json_array(1.0/3);
select json_valid('01'),json_valid('bad'),json_valid('[1,]'),json_valid('[1,]',2),json_error_position('[1,}'),json_error_position('{"x":}');
select json_array(x'abcd');
select json_extract('[1]', 'abc');
select json_object(3, 'a');
select json_object('a');
select json_set('{}','$.foo');
select json_valid('1',0);
select json_extract('1'),json_type('1'),json_remove(' [2] '),json_replace(' {} '),json_set(' 1 ');
select json('garbage');
select date('2001-02-29'), date('2021-02-30','+1 month'),date('2024-02-29','+1 year','floor'), date('2024-01-31','+1 month'), date('2024-01-31','+1 month','floor'), time('24:30:00'),datetime('2000-01-02T24:55:43Z'),datetime('2000-01-02T24:55:43Z','+0 seconds');
select strftime('%F %T %H %M %S %R %Y %m %d %f %s %J %j %w %u %W %U %V %G %g %k %l %e %I %p %P %%', '2024-02-29 05:06:07.876'), julianday('2024-02-29 05:06:07.876'),unixepoch('1969-12-31 23:59:59.999','subsec'),strftime('%s','1969-12-31 23:59:59.999'), date('12:34'), datetime('0'), date('10000000');
select timediff('2024-03-31','2024-02-29'),timediff('2024-02-29','2024-03-31'),timediff('2023-02-28','2024-02-29'), timediff('2024-03-01','2024-01-31'), timediff('2024-01-31','2024-03-01');
select time('24:00:00'),datetime('2024-01-01 24:00:00'),datetime('2024-01-01 24:00:01'),datetime('2024-01-01t12:00Z'),datetime('2024-01-01 12:00+02:30'),datetime('24:00','+0 days'), datetime('2024-01-01 10:11:59.9998','subsec'), datetime('2024-01-01 00:00:03.9999','subsecond');
select date('2024-02-31'), date('0000-02-29'), date('-0001-01-01'),strftime('%Y|%F|%J','-0012-01-01'),strftime('%J','1970-01-01'),strftime('%J','2000-01-01 12:00'),strftime('%s','2020-02-01 12:03:04.5','subsec'),date(0,'unixepoch'),datetime('0','auto'),date(0,'julianday'),date('1969-12-31T23:59:59-05:00');
select datetime('2024-01-31','+1 month','floor'), datetime('2024-01-31','+1.5 months'), date('2024-01-31','+1 month','+0 days','floor'), datetime('2024-03-01','-1.5 months'),datetime('2000-01-01','-1.5 years'),datetime('2024-01-31','+0000-01-00'),datetime('2023-01-01','weekday 0'),date('2024-01-01','+02:00:00.567');
select datetime('-1','unixepoch'),datetime(1720000000,'auto'),datetime(1720000000), date(' 2024-01-01'),datetime('2023-05-01Z'), datetime('03:04+14:59'), date('Jan 1 2000'),time('HH:MM'), datetime('0','unixepoch','unixepoch');
select datetime('2000-01-01','+1 year','-2 days','+3 hours'),strftime('%Y-%m-%d','2024-06-01','start of month','+1 month','-1 day'),date('2021-01-01','weekday 2'),julianday('2000-01-01 12:00'),time('23:45','+2 hours');
select unixepoch('2024-01-01'), unixepoch('2024-01-01 12:34:56.789','subsec'),strftime('%J %s %f','2024-02-29 23:59:59.999'),strftime('%q',0),date(NULL),strftime(NULL,1);
select strftime('%Y-%m-%d %G-%V-%u %j %W %U %I:%M %p','2021-01-01 13:15:00'),strftime('%Y-%m-%d %G-%V-%u %j %W %U %I:%M %p','2023-12-31 00:01');
select timediff('2024-02-29T04:05:06.078','2020-01-01T22:44:55.790'), datetime('2024-01-05','+0001-02-03 04:05:06.007','subsec'),strftime('%s',2451545.0), datetime(2451545.0,'julianday');
select unistr('A\0042\+01f600\u03bc\U00000021'), unistr_quote(char(10)),unistr_quote('a''b'),unistr_quote(null),subtype(json('true')),subtype(json_quote('hello')),subtype(123),sqlite_compileoption_used('sqlite_threadsafe'),sqlite_compileoption_used('THREADSAFE=1');
select unistr('\n');
select likelihood('X',1.5);
select abs(123),unistr(123), typeof(unistr(123)), unistr_quote(123),sqlite_compileoption_get(99),sqlite_compileoption_used(null),sqlite_log(0,'foo');
select sqlite_version(),sqlite_source_id(),sqlite_compileoption_get(0),sqlite_compileoption_used('ENABLE_MATH_FUNCTIONS'),sqlite_compileoption_get(37), sqlite_compileoption_get(-1);
select likelihood(2,1);
select likelihood(2,0.5);
select date('2021-02-31','start of month'),date('2021-02-30','+1 year'), date('2021-02-30','+0 days','+1 month'),date('2021-02-30','floor'), date('2021-02-30','-1 month'),date('2021-02-30 04:00','+1 month');
select unistr_quote(char(1)||'x\x'),unistr_quote(char(127)),unistr_quote(x'ABCD');
select hex(jsonb('[1,2.0,true,false,null,"x"]')), hex(jsonb_array(1,2.0,'x')), hex(jsonb_object('k','v')), hex(jsonb('{k:2}')),hex(jsonb('{"k":2}')),hex(jsonb('[]')),hex(jsonb('{}')),hex(jsonb('"é"')),hex(jsonb('"a\n"'));
select hex(jsonb_set('{}','$.foo', 'bar')), hex(jsonb_insert('{}','$.foo', 'bar')), hex(jsonb_object('x',json_array(2))), hex(jsonb_array('abc',char(10))),hex(jsonb_array(null,'abc')), hex(jsonb('0xFF')), hex(jsonb('1.')),hex(jsonb('NaN')),hex(jsonb('Infinity'));
select json_valid(jsonb('1')),json_valid(jsonb('1'),4),json_valid(jsonb('1'),8),json_valid(jsonb('1'),1),json_valid(jsonb('1'),2),json_type(jsonb('1')),json(jsonb('1')),json_quote(jsonb('1')), subtype(jsonb('1'));
select hex(jsonb_extract('{"x":[1,2]}','$.x')),hex(jsonb_extract('{"x":[1,2]}','$.x[0]')),json_type(x'00'),json(x'00'),jsonb_extract('{"x":[1,2]}','$.x[0]');
select json_array_insert('[1,2,3]','$[1]',4), json_array_insert('[1,2]','$[#]',3),json_array_insert('[1,2]','$[3]',4), json_array_insert('[1,2,3]','$[#-2]',4);
select json_array_insert('[1]','$',3);
select hex(jsonb(' { a: 2, b: [3,], c: 0xFF, d: NaN, e: Infinity }')),hex(jsonb_set('{"a":2}','$.a','q')),hex(jsonb_patch('{"a":2}','{"b":"x"}')),hex(jsonb_insert('{}','$.x.y','v')), hex(jsonb_set('[]','$[#]','v')), hex(jsonb('1.23e2')),hex(jsonb('1.')),hex(jsonb('+.3')),hex(jsonb('+42'));
select json_valid(jsonb('[1,2]'),5), json_error_position(jsonb('[1,2]')),json_array(jsonb('[1,2]')),json_quote(jsonb('"q"')), json(jsonb('"q"'));
select hex(jsonb('{"a":[1,2,3,{"label":"A 🩸","ok":true}],"b":null}')), json(jsonb('{"a":[1,2,3,{"label":"A 🩸","ok":true}],"b":null}'));
select json(jsonb_set(jsonb('{"foo":"hello"}'),'$.xyz',json_array(2),'$.k','hi')), json_extract(jsonb('[1,2,3]'),'$[1]'),hex(jsonb_remove(jsonb('[true,false,null]'),'$[1]')), jsonb('[true,2]')->>1;
select (1,2)=(1,2), (1,null)=(2,2), (1,null)=(1,2), (1,null) is (1,null), (1,null)<(1,2), (1,2) between (1,1) and (1,3), (2,3) in ((1,2),(2,3)),(2,null) in ((1,2),(2,3));
select (1,2);
select (1,2) in (1,2);
select (1,2)=(1,2,3);
select 1 in ((1,2),(2,3));
select (1,2) in ((1,2,3));
select (1,2) is null;
select case (1,2) when (1,2) then 1 else 0 end;
select (1,2) in ();
select (1,2) is not distinct from (1,2);
select "xyz";
select [xyz];
select "bad name";
select A COLLATE xyz;
select 'a' COLLATE xyz;
select 1 is true,1 is (true),2 is +true;
select ~'1.2e4',1<<'2e3';
select 1 | -1.5, '2e3' % 7;
select -0x8000000000000000;
select 0xfffffffffffffffff;
select -0xFFffffffffffffffff;
select 0x0000ffffffffffffffff;
select 1_2_3;
select 1e;
select X'Fn';
select x'1';
select 1 like 1 escape 'ab';
select 1='a' collate foo;
select 'a' COLLATE bar='a';
select 1e999,1e-999;
select cast(-1.75 as integer),'2.0e3'%7, '5.2'%2, '42x'%3, '12x'+1, typeof('12x'+1);
select 5e-324,1e-320,1e-310,1e-308,1e308,1.7976931348623157e308,2.2250738585072014e-308,cast('9.465651e-184' as real),1.0/3,1e17,1.0e-5,0.1+0.2;
select 0123;
select 1e-;
select 1e+abc;
select 1e;
select 1e2x;
select 1e_2;
select 1e2_1;
select 1_e2;
select 1._2;
select 1_.2;
select 1_2_3;
select 123_;
select 1__2;
select 1__A;
select 0x1g;
select 0x;
select 0x_1;
select 0x1_2;
select 0x1_;
select 0xAB_CD;
select 0xA_Z;
select 1foo;
select 1é;
select 1$xx;
select 1.2.3;
select 1..2;
select .1e+2;
select 1e2e3;
select .1e-;
select ..?;
select ?0;
select ?9999999;
select :;
select $;
select @;
select !;
select ^;
select x;
select X 'FF';
select X'FF'foo;
select x'FFZ';
select $var::nam(abc);
select ?32766, ?0123, ?, @x, $abc, :var;
select ;
select;
select 1+;
select () ;
select true false;
select select;
select where;
select 1 where;
select TRUE IS NOT TRUE;
select 1=;
select case then end;
select case when then 1 end;
select cast(1 as);
select cast(1 as integer(10));
select cast('abc' as varchar(2));
select null ISNULL, true NOTNULL, 1 not null;
select abs();
select nullif(1);
select ifnull(1);
select count(*,1);
select max();
select sum(distinct 1,2);
select sum(1) filter (where 0);
select 1 not like null;
select 1 glob null;
select 1 match 'x';
select (2 collate binary) like (3 collate nocase);
select 2 between 1 and 2 and 3;
select 2 not between 1 and 2 or null;
select 1 as "ü";
select 1+2<<3|2,1&3+2,1||2*3;
select 1 like 2 escape null;
select 1 is true and false;
select quote(char(0)),length(char(0)),octet_length(char(0)),hex(char(0));
select -9223372036854775808, abs(-9223372036854775808);
select 'one' || NULL;
select 1 = '1';
select upper('éßа'),unicode(char(128512));
select lower(123),length(-123),typeof(coalesce(null,1.0));
select coalesce(1);
select sqlite_compileoption_get(null),sqlite_compileoption_used('sqlite_');
select 1.0 'alias';
select typeof(1+2),typeof(1.0+2.0),typeof(1/0),typeof(1.0/0);
select 1 is not distinct from null;
select 1==1, 1<>2, 1!=null;
select 1 from (select 1) where 0 and abs(-9223372036854775808);
select 0 and abs(-9223372036854775808);
select 1 or abs(-9223372036854775808);
create table t(a text,b,c blob);insert into t values(1,1,1);select a=b,b=a,b<a,a=+b,cast(b as text)=a,b in (a),a in(b),a=c,a=1 from t;
select typeof(cast(x'FF80' as text)),hex(cast(x'FF80' as text)),hex(cast(cast(x'FF80' as text) as blob)), length(cast(x'FF80' as text)), octet_length(cast(x'FF80' as text)),unicode(cast(x'FF80' as text));
select hex(cast(x'FF80' as text)||'a'),hex('a'||x'FF80'),hex(substr(cast(x'61FF8062' as text),2,1)),hex(replace(cast(x'61FF8062' as text),'a','b'));
select cast(x'FF80' as text) = cast(x'FF80' as text), cast(x'FF80' as text) = 'FF80', cast(x'FF80' as text) > 'a', cast(x'FF61' as text) = cast(x'FF41' as text) collate nocase;
select hex(trim(cast(x'20FF8020' as text))),hex(upper(cast(x'61FF62' as text))),hex(lower(cast(x'41FF42' as text))),hex(quote(cast(x'FF2700' as text)));
select hex(cast(x'FF80' as text)||cast(x'FF80' as text)), hex(cast(x'FF80' as text)||x'FF80'),hex(concat(cast(x'FF80' as text),x'FF80')),unicode(cast(x'80' as text));
pragma encoding='UTF-16be';create table t(x text); insert into t values('🐸é漢');select hex(x),length(x),octet_length(x),hex(cast(x as blob)),hex('🐸é漢'),octet_length('🐸é漢'),hex(123),octet_length(123),hex(cast(123 as blob)),cast(x'0041' as text),hex(cast(x'0041' as text)) from t;
pragma encoding='UTF-16be';select hex(upper('ab')),hex(123),hex(123.0),hex('123'),hex(cast(123 as text)),octet_length(1),octet_length(null),hex(x'FF80'),hex(cast(x'FF80' as blob)),hex(char(65)),hex('x'||'y'),hex(printf('%d',1)),hex(json('true'));
pragma encoding='UTF-16be';select cast(x'00310032' as integer),cast(x'3132' as integer),cast(x'00310032' as real),cast(x'3132' as real), hex(x'0061'||'b'),hex(upper(x'0061')),hex(substr(x'0061',1,1)),hex('😀'), octet_length('😀'),hex(cast(null as blob)),octet_length(1.0);
pragma encoding='UTF-16le';create table t(x text); insert into t values('🐸é漢');select hex(x),length(x),octet_length(x),hex(cast(x as blob)),hex('🐸é漢'),octet_length('🐸é漢'),hex(123),octet_length(123),hex(cast(123 as blob)),cast(x'0041' as text),hex(cast(x'0041' as text)) from t;
pragma encoding='UTF-16le';select hex(upper('ab')),hex(123),hex(123.0),hex('123'),hex(cast(123 as text)),octet_length(1),octet_length(null),hex(x'FF80'),hex(cast(x'FF80' as blob)),hex(char(65)),hex('x'||'y'),hex(printf('%d',1)),hex(json('true'));
pragma encoding='UTF-16le';select cast(x'00310032' as integer),cast(x'3132' as integer),cast(x'00310032' as real),cast(x'3132' as real), hex(x'0061'||'b'),hex(upper(x'0061')),hex(substr(x'0061',1,1)),hex('😀'), octet_length('😀'),hex(cast(null as blob)),octet_length(1.0);
""".strip().splitlines()


def float_samples():
    # Keep batches below the select-list limit and each case independently replayable.
    rng = random.Random(123)
    numbers = [round(rng.uniform(1, 10), n) for n in range(1, 17) for _ in range(32)]
    numbers.extend(n / 37 for n in range(1, 300))
    rng = random.Random(123)
    numbers.extend(rng.uniform(1, 10) * 10 ** rng.randint(-270, 270) for _ in range(12500))
    numbers.extend(round(rng.uniform(1, 10), n) * 10 ** rng.randint(-270, 270)
                   for n in range(4, 17) for _ in range(180))
    for i in range(0, len(numbers), 48):
        yield "SELECT " + ",".join(map(str, numbers[i : i + 48])) + ";"


def printf_samples():
    flags = ["", "+", "0", " ", "-", "#", ",", ",020", "#.0", "-08", "08.3", "+.4"]
    reals = ["0", "-1", "1234.125", "123456.78", "NULL", "1e-8", "1e18"]
    sets = [
        (flags, "dxoXuip", ["0", "-1", "1234", "0x7fffffffffffffff", "NULL"]),
        (flags, "fegGE", reals),
        ([".14", ".15", ".16", ".17", ".20", "!.17", "!.20", "!.26"],
         "feg", [*reals, "1.0/3", "0.1"]),
        (["", "0", " ", "-", "#", ",", "#.0", "-08", "08.3", "+.4"],
         "Qqswz", ["'a''b'", "'xyz'", "'\"xy'", "NULL", "char(9)", "'abc''déf'"]),
    ]
    for spec in sets:
        fields = [f"quote(printf('%{flag}{kind}',{value}))"
                  for flag, kind, value in product(*spec)]
        for i in range(0, len(fields), 30):
            yield "SELECT " + ",".join(fields[i : i + 30]) + ";"


def match_samples():
    text = ["hello", "é", "a", "A", "aab", "b", "B", "abc", "x", "éa", "😀",
            "ä🐸", "", "]", "-"]
    patterns = ["*", "?", "[]", "[]]", "[a-z]", "[a-]", "[^a]", "[!A-Z]",
                "a*", "*a*", "*[a-c]", "*?a", "**?", "*[]a]", "[🐷-🐺]",
                "[z-a]", "[-a]", "a**b", "[", "[abc", "*?*a*"]
    cases = [f"'{s}' GLOB '{pattern}'" for s, pattern in product(text, patterns)]
    text = ["x", "ä", "X", "A", "_", "%", "a%", "ab", "a_", "aX", "b", "!", "ba", ""]
    patterns = ["%", "_", "_%", "_!", "%%", "!%", "!_", "_%", "x", "!x", "!!",
                "a%", "aX", "a!!", "X_", "Ax"]
    cases.extend(f"'{s}' LIKE '{pattern}' ESCAPE '{esc}'"
                 for s, pattern, esc in product(text, patterns, ["%", "_", "x", "!", "ä"]))
    for i in range(0, len(cases), 30):
        yield "SELECT " + ",".join(cases[i : i + 30]) + ";"


def json_samples():
    values = [
        "", "{", '{"x":', "123,", "[1,", "[1,]", "[1 }", "{a", "{a:}", '"abc',
        '["🐸",}', "bad", "123x", "[x,2]", "true false", "03", "[1,,2]", "{foo:bar}",
        '{"a":1,"b":}', '["x"', "[ ", "  ", "null   \n", "//1\n3", "//2", "[/**/]",
        "+1", "-0x1234", "+0xFF", "-0", "1.2e+2", "Infinity", "-Infinity", "NaN",
        "-NaN", "QNaN", "sNaN", "TRUE", "True", "false", "[1e+]", r"['A\'B']",
        '{"x":"x\ty"}', r'{"x":"x\u001by"}', r'{"x":"\ud83d\udc38"}',
        r'{"x":"\ud001"}', "[1,/* comment */2]", "{ abc: 'ok', xy: [1,], }",
        "{é:45}", "{7:3}", "{_foo:3}", "{$bar:3}", r"['\x31']", r"['\0']",
        r"['\v']", r'{ "x" : "a\z" }', r'"\xFF"', "-Inf", "null2", r'"\u0000"',
        "1..", "1.e+2", "1e-", "[1, 2,", "{foo:1,", "[true", "{}[]",
        r'{"foo":"\u00ff"}', '"aaaa","bbbb"', "[1,2,null,true,3.456,7E4]",
        '{"a":2,"a":3}',
    ]
    for value in values:
        s = "'" + value.replace("'", "''") + "'"
        yield f"SELECT json_valid({s}),json_valid({s},2),json_error_position({s});"
        yield f"SELECT json({s}),hex(jsonb({s}));"
    for path in ["$.a", "$.b", "$.b[#-1]", "$.b[#]", "$.b[-1]", "$.b[03]", "$.b[00]",
                 '$."a.b"', "$.b[3.]", "$.b[#-5]", "$.b[1].c", "$.a[2]", "$.c[abc]",
                 "$.b[xx]", "abc", "$.", "..", "$[0]", "$[]", "$.a."]:
        doc = '{"a":"foo","b": [1,2,3], "a.b":2}'
        yield f"SELECT json_extract('{doc}','{path}');"


def text_samples():
    payloads = ["FF8061", "00FF", "FF0A5C2780", "FF8027", "61FF8062", "C2",
                "80C2A0FF", "F4908080", "EDA080", "4142FF0062", "F09F90B8FF80", "610062"]
    for mode in ["-list", "-quote", "-json", "-csv", "-tabs"]:
        for payload in payloads:
            value = f"cast(x'{payload}' as text)"
            yield mode, f"select {value} as a,quote({value}) as q,cast(x'00AA61' as text) as b;"


def run(exe, sql, mode):
    args = [str(exe.resolve())]
    if mode:
        args.append(mode)
    result = subprocess.run(
        [*args, ":memory:", sql],
        capture_output=True, timeout=10, check=False,
    )
    return result.returncode, result.stdout, result.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite3", type=Path)
    parser.add_argument("bloodlite", type=Path)
    args = parser.parse_args()
    failures = 0
    queries = [*CASES, *float_samples(), *printf_samples(), *match_samples(), *json_samples()]
    trials = [(None, sql) for sql in queries] + list(text_samples())
    for mode, sql in trials:
        expected = run(args.sqlite3, sql, mode)
        actual = run(args.bloodlite, sql, mode)
        if expected != actual:
            print("FAIL", mode, sql)
            print("SQLite", repr(expected))
            print("BloodLite", repr(actual))
            failures += 1
    print(f"{len(trials) - failures} passed, {failures} failed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
