#!/usr/bin/env python3
"""Exercise reuse of released roots during multi-page catalog growth.

Each database starts empty. Reopen after every mutation, compare every byte
and shell stream at each boundary, and stop at the first discrepancy.
"""
import argparse
import itertools
import json
from pathlib import Path
import subprocess
import tempfile


def cases(stress=False):
    patterns = [
        ('unique', 'k INT UNIQUE,v TEXT UNIQUE,z BLOB'),
        ('auto', 'k INTEGER PRIMARY KEY AUTOINCREMENT,v TEXT,z BLOB'),
        ('both', 'k INTEGER PRIMARY KEY AUTOINCREMENT,v TEXT UNIQUE,z BLOB UNIQUE'),
        ('wide', "k INT UNIQUE,v TEXT UNIQUE,z BLOB DEFAULT '" + 'x'*900 + "'"),
    ]
    sizes=((512,8),(512,15),(512,26),(1024,23))
    order=[3,1,6,2,5]
    counts=(2,3,5)
    if stress:
        sizes=((512,10),(512,17),(512,21),(512,32),(1024,31),(2048,47))
        order=[7,2,5,4,1,6]
        counts=(2,4,6)
        patterns[3]=('wide', "k INT UNIQUE,v TEXT UNIQUE,z BLOB DEFAULT '" + 'x'*1480 + "'")
        patterns.append(('regular','k INT,v TEXT,z BLOB'))
    for mode,(width,count),drops,(tag,body) in itertools.product(
            ('NONE','INCREMENTAL','FULL'), sizes,counts,patterns):
        ddl = f'PRAGMA page_size={width}; PRAGMA auto_vacuum={mode};'
        ddl += ''.join(f'CREATE TABLE src{i:02}(id INTEGER PRIMARY KEY,v TEXT);' for i in range(count))
        ddl += "INSERT INTO src00 VALUES(31,'kept');"
        unlinks=[f'DROP TABLE src{i:02};' for i in order[:drops]]
        name = f'{mode}-{width}-{count}-{drops}-{tag}'
        yield name, [ddl,*unlinks,
            f'CREATE TABLE fresh({body});SELECT name,rootpage FROM sqlite_schema ORDER BY rowid;PRAGMA freelist_count;',
            "INSERT INTO fresh VALUES(9,'abc',x'07'),(4,'cde',x'ff');SELECT * FROM src00;",
            "BEGIN;INSERT INTO fresh VALUES(3,'rollback',NULL);ROLLBACK;",
            "SELECT k,v,hex(z) FROM fresh ORDER BY k;PRAGMA integrity_check;",
        ]


def run(program,db,sql):
    p=subprocess.run([program,db],input=(sql+'\n').encode(),capture_output=True,timeout=20)
    return p.returncode,p.stdout,p.stderr,db.read_bytes() if db.exists() else b''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite',type=Path)
    parser.add_argument('bloodlite',type=Path)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--case',default='')
    parser.add_argument('--stress',action='store_true',help='Alternate drop orders, record sizes, and page sizes')
    opt=parser.parse_args()
    progs=[opt.sqlite.resolve(),opt.bloodlite.resolve()]
    if progs[0].samefile(progs[1]):parser.error('expected independent executables')
    total=n=0
    failed=[]
    for name,steps in cases(opt.stress):
        if opt.case not in name:continue
        n+=1
        with tempfile.TemporaryDirectory() as work:
            for i,sql in enumerate(steps):
                total+=1
                a,b=[run(exe,Path(work)/f'{k}.db',sql) for k,exe in enumerate(progs)]
                if a[0]!=0 or a[2]:raise RuntimeError((name,i,a[:3]))
                if a!=b:
                    p=next((k for k,(x,y) in enumerate(zip(a[3],b[3])) if x!=y),min(len(a[3]),len(b[3])))
                    failed.append(dict(case=name,step=i,offset=p,oracle=[a[0],repr(a[1][-120:]),repr(a[2][:100]),a[3][p:p+16].hex()],candidate=[b[0],repr(b[1][-120:]),repr(b[2][:100]),b[3][p:p+16].hex()]))
                    print(name, i, p, a[3][p:p+12].hex(),b[3][p:p+12].hex(),repr(b[2][:80]))
                    break
            else:
                check=run(progs[0],Path(work)/'1.db','PRAGMA integrity_check;')
                if check[:3]!=(0,b'ok\n',b''):raise RuntimeError((name,'integrity',check[:3]))
    if not n:parser.error('no matching cases')
    print(f'{total-len(failed)}/{total} matched steps, {n-len(failed)}/{n} exact histories')
    if opt.report:opt.report.write_text(json.dumps(dict(histories=n,steps=total,failures=failed),indent=2)+'\n')
    return int(bool(failed))


if __name__=='__main__':raise SystemExit(main())
