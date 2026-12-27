from subprocess import run
from pathlib import Path
import tempfile,sys
def scripts_to_test():
    scripts=[]
    for pre in ["", ".param set ?1 12\n.param set ?2 27\n",".param set ?0001 'p'\n.param set :q 16\n",".param set @foo 31\n.param set :q 10\n.param set ?1 15\n"]:
        for sql in ["select ?,?1,?2,?;","select ?,?0001,?01,?1;","select ?01, ?1,?;","select :q,?1,?2;","select @foo,?1,:q,?2;","select ?0;","select ?32767;","select ?32766,?;","select ?32766, :z;","SELECT :1, @foo, ?1;","select $x::part(a),$x::part(a),:q,?2;","SELECT :,@;","select '?' as a, ?+1 as b;","select (?+2)*3, :q is null;","select coalesce(:q, 456);","SELECT ? UNION ALL SELECT ?;", "SELECT ?,?2,?01,?1,?001;", "SELECT 1 WHERE ?;","VALUES(?,?1,?2);","SELECT ?1='12', ?1=12, ?1||?2;","SELECT ?1, abs(?1), ifnull(?2,:q)","SELECT 5 IN (1,?);","SELECT * FROM (SELECT ?1 AS v);","WITH q(n) AS (SELECT ?1) SELECT * FROM q;","CREATE TABLE v(a TEXT); INSERT INTO v SELECT ?1; SELECT * FROM v;","CREATE VIEW v AS SELECT ?1;","CREATE TABLE c(x DEFAULT (?1));","CREATE TABLE c(x CHECK (x>?));","CREATE TABLE c(x); CREATE INDEX i ON c(?)","CREATE TABLE c(x DEFAULT ?1);","CREATE TABLE c(x,y AS (?1))","CREATE TABLE c(x); CREATE INDEX i ON c(x) WHERE x>?1;","CREATE TABLE c(x);CREATE TRIGGER z AFTER INSERT ON c BEGIN SELECT ?1;END;","WITH RECURSIVE q(x) AS (SELECT ?1 UNION ALL SELECT x+1 FROM q WHERE x<?1+3) SELECT * FROM q;"]:
            scripts.append(pre+".headers on\n"+sql+"\n")
    for val in ["+4","37+5","-44","3.25","x'0201'","0x99","null","1||2","'ü'","'123'"]:
        for sql in ["select ?1,?2,typeof(?1),quote(?1);","select ?+3, ?+0.125;","select ?1, typeof(?1) union select ?2,typeof(?2);","select ?1 IS NOT NULL as a, ?2 as b;","select ?1 || :q","select ?1*?2;"]:
            scripts.append(".param set ?1 "+val+"\n.param set ?2 12\n"+sql+"\n")
    scripts.extend([".param init\nselect ?0;\n",".param list\nselect ?0;\n",".param set :x 42\n.param clear\nselect ?0;\n",".headers on\nSELECT 1;\n",".headers on\n",".param set :a 5\n","--empty\n","\n"])
    for pre in ["",".param init\n"]:
        for p in ["?0", "?0,?", "?0 + 1","1,?0,?2", "?0,1,2,3,4","?32767", "?32767,1","?32766,?","?32766,?1,?", "?32766,?0123,?", "?32766, ?0123, ?, @x, $abc, :var","?32766,?,@x","?32766,?,1","?32766,?,:y, :z","?32766,?,?,?","?32766,:a","?32766,:a, :b, 1","?32766,@x,?1", "1, 2, 3, 4, 5, ?0","1, 2, 3, 4, 5, ?32766,?"]:
            scripts.append(pre+"SELECT "+p+";\n")
    return scripts
def main():
    a,b=map(lambda x:str(Path(x).resolve()),sys.argv[1:3])
    scripts=scripts_to_test()
    bad=0
    with tempfile.TemporaryDirectory() as work:
        for i,s in enumerate(scripts):
            values=[]
            for exe in [a,b]:
                path=Path(work)/'case.db'
                path.unlink(missing_ok=True)
                p=run([exe,'case.db'],input=s.encode(),cwd=work,capture_output=True,timeout=10)
                values.append((p.returncode,p.stdout,p.stderr,path.read_bytes() if path.exists() else None))
            if values[0]!=values[1]:
                bad+=1
                if bad<30:print(i,repr(s.splitlines()[-1]),repr(values[0][:3])[:190],repr(values[1][:3])[:190])
    print(len(scripts)-bad,"passed,",bad,"failed")
    return int(bool(bad))
if __name__=="__main__":raise SystemExit(main())
