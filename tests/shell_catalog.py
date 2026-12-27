#!/usr/bin/env python3
"""Compare catalog dot commands in independently created and restarted files."""
import argparse, json, subprocess, tempfile
from pathlib import Path

FIXTURES = {
    'quoted': r'''CREATE TABLE Alpha(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, "a b" BLOB);
INSERT INTO Alpha(code,"a b") VALUES ('O''Malley',x'ABCD'),('first'||char(10)||'line',NULL);
CREATE INDEX ix ON Alpha("a b");
CREATE INDEX calc ON Alpha(lower(code));
CREATE TABLE "select"("rowid" text,"with" int);
INSERT INTO "select" VALUES ('x',4);
CREATE TABLE [space name]("q""uote" text, value int);
INSERT INTO [space name] VALUES ('test',3);
CREATE TABLE `beta`(a TEXT PRIMARY KEY, b REAL) WITHOUT ROWID;
INSERT INTO beta VALUES ('test',3.5);
CREATE VIEW "v w" AS SELECT id,code AS "new code" FROM Alpha;
CREATE TRIGGER tr AFTER DELETE ON Alpha BEGIN DELETE FROM beta; END;
''',
    'keys': r'''CREATE TABLE "select"(x INTEGER PRIMARY KEY AUTOINCREMENT);
INSERT INTO "select" VALUES(NULL);
CREATE TABLE capA(x,"rowid","_rowid_","oid");
CREATE TABLE gen(a INTEGER,b TEXT GENERATED ALWAYS AS (upper(a)) STORED, c AS (a*2));
INSERT INTO capA VALUES (4,5,6,7);
INSERT INTO gen VALUES(3);
CREATE TABLE Ab(a,b);
INSERT INTO Ab VALUES('hi'||char(0)||'bye',char(9,127));
CREATE INDEX aBIX ON Ab(a);
CREATE INDEX nested ON Ab((b));
CREATE VIEW q AS SELECT * FROM Ab;
''',
    'indexes': r'''CREATE TABLE Apples(id INTEGER PRIMARY KEY, q TEXT UNIQUE);
CREATE TABLE capA(x,"rowid","_rowid_");
CREATE TABLE "a""b"(x);
CREATE INDEX idxApples ON Apples(q);
CREATE INDEX ci ON Apples(q COLLATE NOCASE);
CREATE INDEX "Q Expr" ON Apples((id+1));
CREATE INDEX X ON capA(x) WHERE x>1;
CREATE VIEW "select" AS SELECT id as "from",q FROM Apples;
INSERT INTO capA VALUES (4,5,6);
''',
    'stats': '''CREATE TABLE a(x INTEGER PRIMARY KEY AUTOINCREMENT);
INSERT INTO a VALUES(NULL);
CREATE TABLE data(x,y);
INSERT INTO data VALUES(1,2);
CREATE INDEX t ON data(y);
ANALYZE;''',
    'wide': '''CREATE TABLE p3(a text default 'x,y',  b text,  c numeric(20,2),    d text,   e text,  f text);
CREATE TABLE p4 (a INT, b TEXT, c REAL, d TEXT, e TEXT, f TEXT, g TEXT, h TEXT);
CREATE TABLE p5(a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,v,w,x,y,z,aa,ab,ac,ad,ae,af,ag);
CREATE VIEW wonderful AS SELECT a AS "very long name", b as "even longer this time", c AS "something else" FROM p4;
CREATE INDEX very_long_extremely_long_long_index_definition_name_so_it_will_overflow ON p5(a,b,c,d,e,f,g,h,i);''',
    'multiline': '''CREATE TABLE w  ( a  int,  b TEXT , c AS (1 + 3) );
CREATE TABLE m(
  a INTEGER,
  b TEXT
);
CREATE TABLE ss (a INT  check (  a  >  2 )  , b TEXT  );
CREATE TABLE wi ( a INTEGER ,   z TEXT , c VARCHAR ( 8 ) ,d TEXT , b TEXT ,  k TEXT,  check ( a > 3 ) );''',
    'empty': '',
}
COMMANDS = '''.schema
.schema --indent
.schema Alpha
.schema a*
.schema a%
.schema main.Alpha
.schema sqlite_schema
.schema sqlite_master
.schema --nosys
.schema % %
.schema --foo
.dump
.dump --preserve-rowids
.dump --data-only
.dump --nosys
.dump Alpha
.dump a*
.dump --foo
.tables
.tables %
.tables main.%
.tables a*
.tables a% b%
.indexes
.indexes Alpha
.indexes ix
.indexes %
.indexes --expr
.indexes --all
.indexes --sys
.indexes --foo
.indexes -a A%
.indexes --all --sys
.indexes --sys --expr
.indices
.schema %
.schema *
.schema *a
.schema [a-c]*
.schema sqlite%
.schema sqlite_temp_master
.schema --nosys --indent
.schema 'space name'
.schema -indent
.tables 'space name'
.dump --data-only --preserve-rowids
.dump --data-only --nosys
.dump 'space name' calc
.dump % %
.dump --nosys --preserve-rowids
.dump --nosys --preserve-rowids --unknown
.indexes a
.indexes --all A
.indexes --all --expr
.indexes --expr --sys
.indexes --all --unknown
.indexes ix ci
.indexes --all --expr --unknown
.indexes -all
.indices --sys'''.splitlines()

def run(exe, db, script, argv):
    proc = subprocess.run([exe,db]+([script] if argv else []),
                          input=b'' if argv else (script+'\n').encode(),
                          capture_output=True,timeout=12)
    return proc.returncode, proc.stdout, proc.stderr, db.read_bytes() if db.exists() else None

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sqlite',type=Path)
    ap.add_argument('bloodlite',type=Path)
    ap.add_argument('--report',type=Path)
    ap.add_argument('--stress',action='store_true',help='Include late AUTOINCREMENT creation with existing indexes')
    args=ap.parse_args()
    if args.stress:
        late=FIXTURES['keys'].splitlines(keepends=True)
        FIXTURES['late_autoincrement']=''.join(late[2:-1]+late[:2]+late[-1:])
    fails=[]
    count=0
    with tempfile.TemporaryDirectory() as work:
        for name,sql in FIXTURES.items():
            steps=[(sql,False)]+[(s,False) for s in COMMANDS]+[(s,True) for s in ('.schema --nosys','.dump --preserve-rowids','.indexes --all','.indexes --bad','.dump --bad')]
            for j,(script,argv) in enumerate(steps):
                pair=[run(exe.resolve(),Path(work)/f'{name}{k}.db',script,argv) for k,exe in enumerate([args.sqlite,args.bloodlite])]
                count+=1
                if pair[0]!=pair[1]:
                    bad={}
                    for key,a,b in zip(('status','stdout','stderr','database'),*pair):
                        if a==b:continue
                        if isinstance(a,bytes) and isinstance(b,bytes):
                            p=next((i for i,(l,r) in enumerate(zip(a,b)) if l!=r),min(len(a),len(b)))
                            bad[key]=[p,repr(a[p:p+65]),repr(b[p:p+65])]
                        else:bad[key]=[repr(a)[:50],repr(b)[:50]]
                    fails.append([name,'argv' if argv else 'stdin',script if j else 'setup',bad])
                    if j==0:break
    for f in fails[:35]:print(*f)
    print(f'{count-len(fails)} matched of {count}, {len(fails)} differences')
    if args.report:args.report.write_text(json.dumps(dict(total=count,failures=fails),indent=2)+'\n')
    return int(bool(fails))

if __name__=='__main__':raise SystemExit(main())

