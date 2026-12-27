#!/usr/bin/env python3
"""Compare DELETE RETURNING and view expansion across reopen with byte-identical images."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
SEED = "CREATE TABLE t(k INTEGER PRIMARY KEY,a TEXT,b INT); INSERT INTO t VALUES(2,'blue',2),(5,'red',8),(8,NULL,6);"
CHECK = "SELECT rowid,* FROM t ORDER BY rowid;PRAGMA integrity_check;"
CASES = {
 'count': 'DELETE FROM t WHERE k>3 RETURNING k, (SELECT count(*) FROM t);',
 'aggregate': 'DELETE FROM t RETURNING k, (SELECT sum(b) FROM t),(SELECT max(k) FROM t);',
 'scalar': 'DELETE FROM t WHERE k>3 RETURNING k,(SELECT a FROM t ORDER BY k DESC LIMIT 1);',
 'correlated-count': 'DELETE FROM t WHERE k>3 RETURNING k,(SELECT count(*) FROM t u WHERE u.k<t.k);',
 'correlated-key': 'DELETE FROM t RETURNING k,(SELECT t.k);',
 'correlated-text': 'DELETE FROM t RETURNING a,(SELECT upper(t.a));',
 'correlated-exists': 'DELETE FROM t RETURNING k,EXISTS(SELECT 1 FROM t u WHERE u.k=t.k);',
 'correlated-membership': 'DELETE FROM t RETURNING k,k IN (SELECT u.k FROM t u WHERE u.k>=t.k);',
 'mixed': 'DELETE FROM t WHERE b>2 RETURNING *,(SELECT count(*) FROM t) AS n,(SELECT t.k+1) AS next;',
 'alias': 'DELETE FROM t AS z WHERE z.k>3 RETURNING k,(SELECT t.k);',
 'empty': 'DELETE FROM t WHERE 0 RETURNING k,(SELECT t.k),(SELECT count(*) FROM t);',
 'alias-shadow': 'DELETE FROM t WHERE k>3 RETURNING k,(SELECT t.k FROM t ORDER BY t.k DESC LIMIT 1);',
 'nested': 'DELETE FROM t WHERE k>3 RETURNING k,(SELECT (SELECT count(*) FROM t));',
 'subquery-predicate': 'DELETE FROM t WHERE k IN (SELECT k FROM t WHERE k>3) RETURNING k,(SELECT count(*) FROM t);',
 'header': '.headers on\nDELETE FROM t WHERE k>3 RETURNING k,(SELECT count(*) FROM t), (SELECT t.k);',
 'rowid': 'DELETE FROM t RETURNING rowid,(SELECT t.rowid);',
 'first-error': 'DELETE FROM t RETURNING k,(SELECT u.missing FROM t u);',
 'view': 'CREATE VIEW v AS SELECT * FROM v; SELECT * FROM v;',
 'view-pragma': 'CREATE VIEW v AS SELECT * FROM v; PRAGMA table_info(v);',
 'mutual': 'CREATE VIEW a AS SELECT * FROM b; CREATE VIEW b AS SELECT * FROM a; SELECT * FROM b;',
 'mutual-reverse': 'CREATE VIEW a AS SELECT * FROM b; CREATE VIEW b AS SELECT * FROM a; SELECT * FROM a;',
 'quoted': 'CREATE VIEW "Mixed View" AS SELECT * FROM "Mixed View"; SELECT * FROM "Mixed View";',
 'normal': 'CREATE VIEW v AS SELECT * FROM t; CREATE VIEW w AS SELECT * FROM v; SELECT * FROM w;',
 'unused': 'CREATE VIEW v AS SELECT * FROM v; SELECT 1,v FROM t;',
 'normal-qualified': 'CREATE VIEW v AS SELECT * FROM t; SELECT k FROM main.v ORDER BY k;',
 'normal-cross': 'CREATE VIEW v AS SELECT * FROM t; SELECT count(*) FROM t,v;',
 'qualified': 'CREATE VIEW v AS SELECT * FROM main.v; SELECT * FROM main.v;',
}
def execute(exe,directory,sql):
    r=subprocess.run([exe,'data.db'],cwd=directory,input=(sql+'\n').encode(),capture_output=True,timeout=15)
    return {'stdout':r.stdout,'stderr':r.stderr,'status':str(r.returncode).encode(),**{p.name:p.read_bytes() for p in directory.iterdir() if p.is_file()}}
def main():
    a,b=[Path(v).resolve() for v in sys.argv[1:3]]
    report=[]
    for name,query in CASES.items():
        differences=[]
        with tempfile.TemporaryDirectory() as l,tempfile.TemporaryDirectory() as r:
            for i,step in enumerate([SEED,query,CHECK]):
                x,y=execute(a,Path(l),step),execute(b,Path(r),step)
                for k in sorted(x.keys()|y.keys()):
                    if x.get(k)==y.get(k):continue
                    print(name,i,k,repr(x.get(k,b'')[:130]),repr(y.get(k,b'')[:130]))
                    differences.append(dict(step=i,field=k,hashes=[hashlib.sha256(v[k]).hexdigest() if k in v else None for v in [x,y]]))
        report.append(dict(name=name,sql=query,differences=differences))
    hits=sum(not r['differences'] for r in report)
    if len(sys.argv)>3:Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{hits}/{len(report)} exact statements')
    return int(hits!=len(report))
if __name__=='__main__':raise SystemExit(main())
