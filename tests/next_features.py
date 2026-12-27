#!/usr/bin/env python3
"""Exploratory SQL and shell cases. Fail on any difference. Keep raw digests."""
import json,sys,tempfile
from pathlib import Path
from open_gaps import execute,info

def cases():
    seed="CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
    tail="SELECT rowid,* FROM t ORDER BY rowid;PRAGMA integrity_check;"
    for name,stmt in [
        ('explain-update','EXPLAIN UPDATE t SET a=upper(a) WHERE k=2;'),
        ('explain-delete','EXPLAIN DELETE FROM t WHERE k>4;'),
        ('explain-insert-select','EXPLAIN INSERT INTO t(a,b) SELECT a,b+1 FROM t;'),
        ('explain-ignore','EXPLAIN INSERT OR IGNORE INTO t VALUES(9,\'gray\',2);'),
        ('update-tuple','UPDATE t SET (a,b)=(upper(a),b+1) WHERE k>=5 RETURNING k,a,b;'),
        ('tuple-membership',"SELECT k FROM t WHERE (k,b) IN (VALUES(5,8),(2,2)) ORDER BY k;"),
        ('tuple-order',"SELECT k FROM t WHERE (k,b)>(2,4) ORDER BY k;"),
        ('update-from',"CREATE TABLE src(id,x);INSERT INTO src VALUES(2,3),(8,7);UPDATE t SET b=src.x FROM src WHERE k=src.id RETURNING k,b;"),
        ('delete-returning',"DELETE FROM t WHERE k>3 RETURNING k, (SELECT count(*) FROM t);"),
        ('filter-window',"SELECT k,sum(b) FILTER(WHERE b>2) OVER(ORDER BY k ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM t ORDER BY k;"),
        ('exclude-window',"SELECT k,sum(b) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING EXCLUDE CURRENT ROW) FROM t ORDER BY k;"),
        ('groups-window',"SELECT k,count(*) OVER (ORDER BY b GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM t ORDER BY k;"),
        ('recursive-materialized',"WITH q AS MATERIALIZED (SELECT k FROM t) SELECT * FROM q ORDER BY k;"),
        ('right-join',"SELECT l.k,r.k FROM t l RIGHT JOIN t r ON l.k+3=r.k ORDER BY r.k;"),
        ('full-join',"SELECT l.k,r.k FROM t l FULL JOIN t r ON l.k+3=r.k ORDER BY l.k,r.k;"),
        ('json-each',"SELECT key,value,type FROM json_each('[1,2,null]');"),
        ('json-tree',"SELECT key,type,fullkey,path FROM json_tree('[1,[2,3]]');"),
        ('table-valued-pragma',"SELECT name,type,pk FROM pragma_table_info('t') ORDER BY cid;"),
        ('pragma-indexes',"CREATE INDEX idx ON t(b DESC); SELECT name,origin,partial FROM pragma_index_list('t');"),
        ('analyze-index',"CREATE INDEX idx ON t(b DESC); ANALYZE main.idx; SELECT * FROM sqlite_stat1;"),
        ('vacuum-into',"VACUUM INTO 'fresh.db';"),
        ('backup',".backup 'fresh.db'"),
        ('dump',".dump t"),
        ('schema',".schema t"),
        ('indexes',".indexes t"),
        ('tables',".tables"),
        ('mode-insert',".mode insert copy\nSELECT * FROM t ORDER BY k;"),
        ('mode-box',".mode box\nSELECT * FROM t ORDER BY k;"),
        ('shell-once',".once rows.txt\nSELECT a,b FROM t ORDER BY k;"),
        ('save',".save fresh.db"),
        ('fk-error',"PRAGMA foreign_keys=ON; CREATE TABLE child(f REFERENCES t); INSERT INTO child VALUES(99);"),
        ('strict-error',"CREATE TABLE s(x INT) STRICT;INSERT INTO s VALUES('red');"),
        ('recursive-view',"CREATE VIEW v AS SELECT * FROM v; SELECT * FROM v;"),
        ('duplicate-savepoint',"BEGIN; SAVEPOINT x; DELETE FROM t WHERE k=2;SAVEPOINT x;DELETE FROM t;ROLLBACK TO x;RELEASE x;ROLLBACK TO x;COMMIT;"),
        ('rollback-ddl',"BEGIN;ALTER TABLE t RENAME COLUMN a TO x; ROLLBACK;SELECT a FROM t ORDER BY k;")
    ]:
        yield name,[seed,stmt,tail]

def main():
    a,b=map(lambda p:str(Path(p).resolve()),sys.argv[1:3])
    reports=[]
    for label,steps in cases():
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            report={"name":label,"steps":steps,"differences":[]}
            for i,sql in enumerate(steps):
                left=execute(a,Path(l),sql);right=execute(b,Path(r),sql)
                if left==right:continue
                for field in sorted(set(left)|set(right)):
                    x,y=left.get(field),right.get(field)
                    if x==y:continue
                    offset=next((k for k,(u,v) in enumerate(zip(x or b"",y or b"")) if u!=v),min(len(x or b""),len(y or b"")))
                    report["differences"].append(dict(step=i,field=field,first_byte=offset,expected=info(x),actual=info(y)))
            reports.append(report)
            if report["differences"]: print(label,",".join(sorted(set(x["field"] for x in report["differences"]))) or "match")
    matched=sum(not r["differences"] for r in reports)
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports),passed=matched,cases=reports),indent=2)+"\n")
    print(f"{matched}/{len(reports)} match")
    return int(matched!=len(reports))
if __name__=="__main__":raise SystemExit(main())
