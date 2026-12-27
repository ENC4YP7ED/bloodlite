"""Tuple cardinality and error placement under DML and both plan formats."""
import reopen_check
from compare import Step

def histories():
    for table in ('', ' WITHOUT ROWID'):
        seed=Step('CREATE TABLE t(k INTEGER PRIMARY KEY,x INTEGER,y INTEGER)'+table+';INSERT INTO t VALUES(1,2,3);')
        for mode,pre in [('write',''),('auto','EXPLAIN QUERY PLAN '),('off','.explain off\nEXPLAIN QUERY PLAN ')]:
            for n,expr in enumerate(['(x,y)=(wrong,y,k)','(z,x)=(x,y,k)','(z,x)=(y)','(z,x)=(x,w)',
                                     '(z,x)=(u,w)','(x,z)=(x,w)','(x,y)=(y,x)','(x,y)=(coalesce(x,7),y)',
                                     '(x,y)=(abs(k),printf(\'%s,%s\',x,y))','(x,y)=(k,2),x=11']):
                sql=pre+'UPDATE t SET '+expr+' WHERE k=1;\n'
                yield f'{"pk" if table else "ordinary"}-{mode}-{n}',[seed,Step(sql,stdin=True),Step('SELECT * FROM t;PRAGMA integrity_check;')]
if __name__=='__main__':
    raise SystemExit(reopen_check.main('tuple-assignment',histories(),'tuple-assignment.json'))
