#!/usr/bin/env python3
"""Track remaining differences. A mismatch is a failing result, with a reproducer."""
from pathlib import Path
import tempfile,hashlib,subprocess,sys,json,os

def cases():
    setup="CREATE TABLE t(k INTEGER PRIMARY KEY, label TEXT);INSERT INTO t VALUES(1,'first'),(2,'other'),(3,'first');CREATE INDEX ix ON t(label);"
    yield 'file-attach',[setup,"ATTACH 'aux.db' AS aux;CREATE TABLE aux.q(s);INSERT INTO aux.q SELECT label FROM t;DETACH aux;","ATTACH 'aux.db' AS aux;SELECT * FROM aux.q;"]
    yield 'incremental-vacuum',["PRAGMA page_size=512;PRAGMA auto_vacuum=INCREMENTAL;VACUUM;",setup,"DELETE FROM t;DROP INDEX ix;PRAGMA incremental_vacuum(1);","PRAGMA auto_vacuum;PRAGMA page_count;"]
    yield 'full-vacuum',["PRAGMA auto_vacuum=FULL;",setup,"DROP TABLE t;","PRAGMA page_count;"]
    yield 'temp-schema',[setup,"CREATE TEMP TABLE a AS SELECT * FROM t; SELECT name,type FROM sqlite_temp_schema;"]
    yield 'query-plan-join',[setup,".explain off\nEXPLAIN QUERY PLAN SELECT t.k FROM t JOIN t AS t2 USING(label);"]
    yield 'query-plan-group',[setup,".explain off\nEXPLAIN QUERY PLAN SELECT label,count(*) FROM t GROUP BY label;"]
    yield 'explain-insert',[setup,"EXPLAIN INSERT INTO t VALUES(4,'four');"]
    yield 'recursive-trigger',["PRAGMA recursive_triggers=ON;CREATE TABLE a(x INT);CREATE TRIGGER up AFTER INSERT ON a WHEN new.x<30 BEGIN INSERT INTO a VALUES(new.x+1);END;INSERT INTO a VALUES(1);","SELECT count(*) FROM a;"]
    yield 'custom-collation',[setup,"SELECT * FROM t ORDER BY label COLLATE unsupported;"]
    yield 'generated-index',[setup,"CREATE INDEX fx ON t(lower(label));ANALYZE;SELECT * FROM sqlite_stat1;","EXPLAIN QUERY PLAN SELECT * FROM t WHERE lower(label)='first';"]
    yield 'integrity-schema',[setup,"PRAGMA integrity_check(t);"]
    yield 'cli-clone',[setup,".clone duplicate.db"]
    yield 'multi-row-order',[setup,"SELECT group_concat(k ORDER BY label DESC,k) FROM t;"]
    yield 'window-frames',[setup,"SELECT k, sum(k) OVER (ORDER BY label GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW EXCLUDE TIES) FROM t ORDER BY k;"]
    yield 'sqlite-parameters',[".parameter init\n.parameter set :x 15\nSELECT * FROM temp.sqlite_parameters;"]
    yield 'table-information',[setup,"SELECT name,pk FROM pragma_table_xinfo('t') ORDER BY cid;"]
    yield 'pragma-index-list',[setup,"SELECT name,origin FROM pragma_index_list('t');"]
def execute(exe,directory,sql):
    data=(sql+"\n").encode()
    proc=subprocess.run([exe,"data.db"],cwd=directory,input=data,capture_output=True,timeout=25,env=dict(os.environ,TZ="UTC",LC_ALL="C"))
    files={f.name:f.read_bytes() for f in directory.iterdir() if f.is_file()}
    return {"stdout":proc.stdout,"stderr":proc.stderr,"exit":str(proc.returncode).encode(),**files}
def info(v):
    if v is None:return None
    return dict(n=len(v),sha256=hashlib.sha256(v).hexdigest(),prefix=v[:100].hex())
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
            print(label,",".join(sorted(set(x["field"] for x in report["differences"]))) or "match")
    matched=sum(not r["differences"] for r in reports)
    if len(sys.argv)>3:
        Path(sys.argv[3]).write_text(json.dumps(dict(total=len(reports),passed=matched,cases=reports),indent=2)+"\n")
    print(f"{matched}/{len(reports)} match")
    return int(matched!=len(reports))
if __name__=="__main__":raise SystemExit(main())
