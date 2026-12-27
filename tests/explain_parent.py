#!/usr/bin/env python3
"""Compare EXPLAIN of parent inserts in raw and CLI listing form."""
from pathlib import Path
import tempfile, argparse, itertools
from explain_mutations import run

def cases():
    seed='PRAGMA foreign_keys=ON;CREATE TABLE p(id INTEGER PRIMARY KEY,x INT);'
    for field, mode, tail in itertools.product(
            ['x', 'pad TEXT,x INT','x REAL','x TEXT','x INTEGER PRIMARY KEY',
             'x INT UNIQUE','x INTEGER NOT NULL UNIQUE','x INT INDEXED','x TEXT INDEXED','x INTEGER INDEXED'], 
            ['immediate','declared','pragma','disabled'],
            ['VALUES(8,3)','VALUES(8,3),(9,7)','VALUES(8,3) RETURNING *','SELECT 8,3','DEFAULT VALUES','VALUES(8,3),(9,7) RETURNING *']):
        decl=field.removesuffix(' INDEXED')
        if mode=='declared':decl+=' REFERENCES p DEFERRABLE INITIALLY DEFERRED'
        else:decl+=' REFERENCES p(id)'
        sql=seed+f'CREATE TABLE c({decl});'
        if field.endswith(' INDEXED'):sql+='CREATE INDEX lookup ON c(x);'
        if mode=='pragma':sql+='PRAGMA defer_foreign_keys=ON;'
        if mode=='disabled':sql+='PRAGMA foreign_keys=OFF;'
        yield sql,'INSERT INTO p '+tail
    for parent,child in [('a TEXT PRIMARY KEY, b INT','x REFERENCES p'),
                         ('a TEXT COLLATE NOCASE PRIMARY KEY,b INT','x TEXT REFERENCES p'),
                         ('a BLOB PRIMARY KEY,b INT','x TEXT REFERENCES p'),
                         ('a INT,b TEXT,PRIMARY KEY(a,b)','x INT,y TEXT,FOREIGN KEY(x,y) REFERENCES p'),
                         ('id INTEGER PRIMARY KEY,x INT UNIQUE','x INT REFERENCES p(x)'),
                         ('id INTEGER PRIMARY KEY,x INT','x REFERENCES p, y REFERENCES p')]:
        for suffix in ['',' RETURNING *',',(2,1)']:
            yield f'PRAGMA foreign_keys=ON;CREATE TABLE p({parent});CREATE TABLE c({child});PRAGMA defer_foreign_keys=ON;', 'INSERT INTO p VALUES(8,3)'+suffix
    for child in ['x INT', 'x INTEGER PRIMARY KEY','x TEXT']:
        for stmt in ['INSERT INTO p(x) VALUES(3)','INSERT INTO p VALUES(1,2) RETURNING *', 'INSERT OR IGNORE INTO p VALUES(3,4)']:
            yield seed+f'CREATE TABLE c({child} REFERENCES p);CREATE TABLE d(y REFERENCES p);PRAGMA defer_foreign_keys=ON;',stmt

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite',type=Path)
    parser.add_argument('bloodlite',type=Path)
    args=parser.parse_args()
    passed=failed=0
    with tempfile.TemporaryDirectory() as left,tempfile.TemporaryDirectory() as right:
        for i,(ddl,stmt) in enumerate(cases()):
            for mode in ['.explain off\n.mode quote\n','']:
                sql=mode+ddl+'\nEXPLAIN '+stmt+';\nSELECT * FROM p;PRAGMA integrity_check;\n'
                a,b=[run(exe.resolve(),Path(db),sql) for exe,db in [(args.sqlite,left),(args.bloodlite,right)]]
                if a==b and a[0]==0: passed+=1
                else:
                    failed+=1
                    x,y=a[1].splitlines(),b[1].splitlines()
                    off=next((k for k,(u,v) in enumerate(zip(x,y)) if u!=v),min(len(x),len(y)))
                    if failed<=40: print(i,'raw' if mode else 'listing',ddl,stmt,repr(a[2] or (x+[b''])[off])[:110],repr(b[2] or (y+[b''])[off])[:110])
    print(f'{passed} passed, {failed} failed')
    return int(bool(failed))

if __name__=='__main__':raise SystemExit(main())
