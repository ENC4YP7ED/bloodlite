#!/usr/bin/env python3
"""Compare calendar and date/time expressions without any wall clock inputs."""
import argparse
import collections
import itertools
from pathlib import Path
import random
import subprocess


def val(s):
    if s is None:
        return 'NULL'
    if isinstance(s, str):
        return "'" + s.replace("'", "''") + "'"
    return str(s)


def date_expr(fn, *params):
    return fn+'('+','.join(map(val, params))+')'


def dates():
    yield from ['0000-01-01', '0000-02-29', '-0001-12-31', '-0100-03-01',
                '-4713-11-24 12:00', '-4713-11-25 01:45:06',
                '1582-10-04', '1600-02-29', '1700-02-28', '1899-12-31', '1900-02-29',
                '1969-12-31 23:59:59.999', '1970-01-01', '1999-12-31 24:00:00',
                '2000-02-29', '2001-02-29', '2020-12-31', '2021-01-01', '2023-02-28',
                '2023-02-29', '2023-02-30', '2023-02-31', '2024-01-31 03:04:05.321',
                '2024-02-29 05:12:53.456', '2024-03-31', '2024-04-31', '2024-12-31',
                '9999-12-31 23:59:59.999', '24:00', '11:59:59.995', '16:05:29.099999-03:00']


def generated_dates():
    g = random.Random(261226)
    for _ in range(600):
        y = g.randrange(1, 9999)
        m = g.randrange(1, 13)
        d = g.randrange(1, 29)
        hour = g.randrange(24)
        minute = g.randrange(60)
        second = g.randrange(60)
        ms = g.randrange(1000)
        yield f'{y:04d}-{m:02d}-{d:02d} {hour:02d}:{minute:02d}:{second:02d}.{ms:03d}'


def probes():
    fmt = '%F %T %Y %m %d %H %M %S %R %f %s %J %j %w %u %W %U %V %G %g %k %l %e %I %p %P %%'
    for d in [*dates(), *generated_dates()]:
        yield 'strftime', date_expr('strftime', fmt, d)
        yield 'strftime', date_expr('strftime','%G-%V-%u, %W %U %j %F %f %s %J',d,'subsec')
    for d in ['2023-01-01','2024-02-29 13:15:29.005','-0004-01-01']:
        for code in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ%':
            yield 'tokens', date_expr('strftime','%'+code,d)
    for d in dates():
        for mod in ['+1 month','+2 months','+1 year','-1 year','-1 month','+1.5 months','-1.5 months',
                    '+1.125 years','-2.25 years','+0 days','-7 seconds','+1.5 days','-1.25 hours',
                    'start of month','start of year','start of day','weekday 0','weekday 6','floor','ceiling',
                    '+0000-01-00','-0000-01-00','+0001-01-02 03:04:05.678','-0000-01-23 03:04:05',
                    '+01:00','-01:30:45.555','+00:00:00.001','+24:00:00','+0.0005 seconds','-0.0005 seconds']:
            yield 'modifiers', date_expr('datetime',d,mod,'subsec')
    for d in dates():
        for mod, floor in itertools.product(
                ['+1 month','-1 month','+1 year','-1 year','+1.5 years','-1.25 months',
                 '+0000-01-00','-0000-01-00','+0001-01-01','-0001-02-01'],
                ['floor','ceiling']):
            yield 'leaps', date_expr('datetime',d,mod,floor,'subsecond')
    for d in dates():
        for mods in [('+1 month','subsec','floor'),('+1 month','+1 month'),
                     ('+1 month','start of month'),('+1 month','+0 days','floor'),
                     ('+1 year','floor','floor'),('+1 month','ceiling','floor'),
                     ('start of month','+1 month','-1 day'),('weekday 5','start of day'),
                     ('-12 months','+1 year','-0.001 seconds'),('subsec','+1 month','floor')]:
            yield 'chained', date_expr('datetime',d,*mods)
    for clock in ['00:00:00','00:00:01','12:34:12','12:34:29','23:59:59','24:00:00']:
        for frac in ['0000','0001','0004','0005','0009','0015','0045','0055','0105','1005',
                     '1234','1235','1245','4995','5005','9955','9985','9990','9994','9995','9999']:
            d = f'2023-12-31T{clock}.{frac}Z'
            for fn in ['datetime','julianday','unixepoch']:
                yield 'fraction', date_expr(fn,d,'subsec')
    for anchor in ['2000-01-01 00:00:00','1969-12-31 23:59:59.999','2024-02-29 12:34:56.789']:
        for n in range(-50,51):
            for unit in ['seconds','minutes','hours','days','months','years']:
                yield 'shift', date_expr('datetime',anchor, f'{n/10000:+.4f} {unit}', 'subsec')
    for stamp in [-210866760001,-210866760000,-62167219200,-1.2345,-1.0005,-0.0015,-0.0005,
                  0,0.0001,0.0005,0.0015,0.499999999,1.0055,2299160.5,2440587.5,2451545,
                  5373484.499999,5373484.5,5373485,1728000000.1235,253402300799.999,253402300800]:
        for mode in ['', 'unixepoch','julianday','auto']:
            for fn in ['datetime','date','time','unixepoch','julianday']:
                yield 'epoch',date_expr(fn,stamp,*([mode] if mode else []),'subsec')
    ds = list(dates())
    for d1,d2 in itertools.product(ds,ds):
        yield 'timediff',date_expr('timediff',d1,d2)
    generated = list(generated_dates())
    for d1,d2 in zip(generated,reversed(generated)):
        yield 'timediff',date_expr('timediff',d1,d2)
        yield 'timediff',f"datetime({val(d2)},{date_expr('timediff',d1,d2)},'subsec')"
    for d in [None,'','03:04','12:34:56Z','12:34:56z',' 12:34','12:34:00.000123',
              '24:00','24:01','24:00:00.0001','24:00:00.001','25:00','00:60','00:00:60',
              '2001-01-01T','0000-00-00','0001-1-1','2024-01-01T12:00:00+05:30',
              '2024-01-01T12:00:00+15:00','2024-01-01T12:00:00-14:59','2024-01-01\t12:00:00',
              '2024-01-01   T T    01:23:45  Z  ','2024-01-01t12:00','2000-01-01Z',
              '2000-12-3112:00:01','2001-04-01 24:00:00Z','2000-01-01   ',' 2000-01-01',
              ' 2451545.0 ','+2451545','-1','-0','2451545e0','-4713-11-24','10000-01-01']:
        yield 'parse',date_expr('datetime',d,'subsec')
    for mod in [None,'','+1','+1d','+1 days','+1.0 DAY','1 hour','1  hours','1\thour',
                '1 days ',' 1 day','+1e2 seconds','+01:30','-01:30:00.123','01:30:00',
                '+24:00','-24:00','+12:34:56Z','+0001-00-00T12:00','+0001-12-00',
                '+0000-00-31','+0001-01-02','-0000-01-00 24:00','+0000-00-00 00:00:00.9999',
                'weekday 7','weekday -1','weekday 1.0','weekday  1','weekday +1',
                'weekday 1.25','weekday 1 ','subsecond','start of week','start of quarter',
                'julianday','unixepoch','auto','ceiling','floor','+1 week','+1 millennium']:
        yield 'modifier_syntax',date_expr('datetime','2024-01-31 12:34:56.789',mod,'subsec')


    for anchor in ['-4713-11-24 12:00','-4713-11-24','-4714-01-01','9999-12-31','9999-12-31 23:59:59.999']:
        for mods in [('-1 day','+1 day'),('-1 month','+31 days'),('-1 month','+1 month'),
                     ('start of month','+1 day','+30 days'),('+1 month','-31 days'),
                     ('+1 day','-1 day'),('+1 year','-365 days'),('+2 years',),('+1000 days',),
                     ('start of month','subsec','+1 month'),('start of year','+1 year'),
                     ('start of year','+364 days'),('start of month','+1 month','-1 day')]:
            yield 'boundary',date_expr('datetime',anchor,*mods)
    for d in ['2023-02-29','2023-02-29 12:00-03:00','2023-02-29 12:00Z','2023-02-29 12:00+00:00',
              '2024-01-31 24:00','02:00+05:00','23:03-07:00','24:00','00:01-03:30','23:59:59.999Z',
              '2000-01-01 02:00+05:00','2024-01-31 13:15','2024-01-31 23:59:59.999-01:30']:
        for mod in ['+1 month','weekday +1','weekday  1','weekday  -1','weekday -1.0','weekday -1e0',
                    'weekday 0','weekday 6','weekday -0','weekday -1','weekday -6','weekday -7',
                    'start of day','start of month','start of year','floor','ceiling','subsec','auto']:
            yield 'zones',date_expr('datetime',d,mod,'subsec')
    # Midpoints on either side of the nearest representable float.
    for sec in range(60):
        for frac in [5,125,555,1025,1125,2055,2225,4505,5005,5505,5605,7705,7775,9805,9985,9995]:
            yield 'midpoints',date_expr('time',f'12:03:{sec:02}.{frac:04}','subsec')
    for year in [-4712,-4400,-4000,-2100,-1900,-1600,-1200,-400,-100,-4,-1,0,1,4,50,100,400,9999]:
        for date in ['01-01','01-03','02-28','02-29','03-01','12-28','12-30','12-31']:
            d=('-' if year<0 else '')+f'{abs(year):04d}-{date}'
            yield 'calendar',date_expr('strftime',fmt,d)
    for first in ['2024-01-31','2024-02-29','2023-02-31','1969-12-31','0876-01-02']:
        for delta in ['+1 month','+1 year','+00:01','+0000-01-00','+1.25 years','-2.5 months','-1 day']:
            for mod in ['+00:00','+1 hour','start of month','weekday 2','floor','subsec','ceiling','+1.0 seconds']:
                yield 'rollover',date_expr('datetime',first,delta,mod,'floor','subsec')


    for base in [0,1,-1,1727332,-1753539,1700000000,-1700000000,-62167219200,253402300799,-210866760000]:
        for ms in [-0.002515,-0.00052,-0.00051,-0.0005,-0.00049,-0.00048,-0.00001,
                   0,0.00001,0.00048,0.00049,0.0005,0.00051,0.00052,0.00099,0.00149,0.12349]:
            for mode in ['unixepoch','auto']:
                yield 'epoch_midpoint', date_expr('datetime',base+ms,mode,'subsec')


    for stamp in [0,2440587.5,2451545,5373484.499999999,5373484.45,1721059.5,2460000.2]:
        for ms in [-60000.5,-1000.5,-999.5,-123.5,-1.5,-0.5,-0.001,0,0.001,0.5,1.5,123.5,999.5,1000.5,60000.5]:
            for mode in ['julianday','auto']:
                yield 'julian_midpoint', date_expr('datetime',stamp+ms/86400000,mode,'subsec')
    for s in ['2001-02-28 12:00:00.001','2023-02-30 12:45:06.007','2024-01-31 16:00:00','2000-02-29 05:45:20.550']:
        for mod in ['+00:00:00.9999','+01:30:45','-24:00:00','24:00','-00:01:00.001','-0000-00-00',
                    '+0000-00-00 24:00:00','+0000-00-01 03:00:00.125','-0001-01-00 03:00',
                    '+0001-01-00 00:01:02.345','+0000-00-30','+0000-00-31','+0001-12-00','+0001-00-00',
                    '00:01:00','-0.123456 weeks','+0.5 minute','+.25 day','-.25 DAYS','1.e+2 hours']:
            for post in ['floor','ceiling','subsec']:
                yield 'combined', date_expr('datetime',s,mod,post,'subsec')


def execute(exe, sql):
    result = subprocess.run([str(exe.resolve()), ':memory:', sql], capture_output=True, timeout=10)
    return result.returncode,result.stdout,result.stderr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite3', type=Path)
    parser.add_argument('bloodlite', type=Path)
    parser.add_argument('--group')
    parser.add_argument('--examples', type=int, default=5)
    args = parser.parse_args()
    fails=collections.Counter()
    total=collections.Counter()
    for name,cases in itertools.groupby(probes(),key=lambda p:p[0]):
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
                print("Statement failed",sql[:140],a[2][:150],b[2][:150])
                fails[name]+=len(fields)
                continue
            for f,x,y in zip(fields,xs,ys):
                if x!=y:
                    fails[name]+=1
                    if fails[name]<=args.examples:
                        print('FAIL',f,repr(x)[:125],repr(y)[:125])
        print(f'{name} {total[name]-fails[name]}/{total[name]}')
    print(f'{total.total()-fails.total()} passed, {fails.total()} failed')
    return int(bool(fails.total()))


if __name__ == '__main__':
    raise SystemExit(main())
