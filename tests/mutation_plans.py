"""CLI mutation plans, binding failures and reopen checks. SQLite is an external oracle."""
import reopen_check
from compare import Step

def statements():
    return [
        ("scan","UPDATE t SET x=y"), ("row","UPDATE t SET x=x+3 WHERE k=3"),
        ("last","UPDATE t SET x=5 WHERE k>=3"), ("first","UPDATE t SET y=1 WHERE k<7"),
        ("both","UPDATE t SET x=5 WHERE k BETWEEN 3 AND 9"),
        ("index","UPDATE t SET y=x WHERE x=3"), ("change-key","UPDATE t SET k=k+9 WHERE k=11"),
        ("using-index","UPDATE t SET x=x+1 WHERE x=3"), ("not-indexed","UPDATE t NOT INDEXED SET y=3 WHERE x=2"),
        ("qualified","UPDATE main.t SET x=2 WHERE k=1"), ("alias","UPDATE t AS a SET x=a.y WHERE a.k=9"),
        ("policy","UPDATE OR IGNORE t SET x=y"), ("replace","UPDATE OR REPLACE t SET x=x+1 WHERE k=9"),
        ("tuple","UPDATE t SET (x,y)=(y,x) WHERE k=4"), ("return","UPDATE t SET x=1 RETURNING y"),
        ("no-target","UPDATE t SET missing=1"), ("no-source","UPDATE t SET y=missing"),
        ("two-bad","UPDATE t SET z=w"), ("bad-filter","UPDATE t SET x=1 WHERE z=5"),
        ("target-first","UPDATE t SET z=x WHERE wrong=2"), ("no-output","UPDATE t SET x=4 RETURNING z"),
        ("missing-tuple","UPDATE t SET (x,z)=(x,w)"), ("bad-tuple-target","UPDATE t SET (z,x)=(x,w)"),
        ("tuple-count","UPDATE t SET (x,y)=(x,y,k)"),
        ("delete","DELETE FROM t"), ("delete-row","DELETE FROM t WHERE k=1"),
        ("delete-index","DELETE FROM t WHERE x=1"), ("delete-more","DELETE FROM t WHERE k>1"),
        ("delete-alias","DELETE FROM t AS a WHERE a.k=9"), ("delete-return","DELETE FROM t RETURNING x"),
        ("delete-no-output","DELETE FROM t RETURNING not_here"), ("delete-qualified","DELETE FROM main.t WHERE k=4"),
        ("not-a-table","UPDATE z SET x=y"), ("not-a-policy","UPDATE OR WRONG t SET x=1"),
    ]

def histories():
    for style in ('rowid','ix','primary'):
        setup='CREATE TABLE t(k INTEGER PRIMARY KEY,x INTEGER,y INTEGER)'
        if style=='primary':setup+=' WITHOUT ROWID'
        setup+=';INSERT INTO t VALUES(2,7,3),(4,1,7),(9,2,7);'
        if style=='ix': setup+='CREATE INDEX ix ON t(x);'
        for mode in ('auto','off'):
            for tag,query in statements():
                sql='.explain '+mode+'\nEXPLAIN QUERY PLAN '+query+';\n'
                yield f'{style}-{mode}-{tag}', [Step(setup),Step(sql,stdin=True),Step('SELECT k,x,y FROM t ORDER BY k;PRAGMA integrity_check;')]

if __name__=='__main__':
    raise SystemExit(reopen_check.main('mutation-plans',histories(),'mutation-plans.json'))
