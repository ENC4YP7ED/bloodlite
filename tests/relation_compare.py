"""Foreign key lifetimes and schema dependencies across independent restarts."""
import compare

STATE='SELECT changes(),total_changes(),last_insert_rowid();'
SHOW='SELECT * FROM c ORDER BY 1; PRAGMA foreign_key_check;'
def scripts():
    for how in ["CASCADE","RESTRICT","NO ACTION","SET NULL","SET DEFAULT"]:
        for timing in [""," DEFERRABLE INITIALLY DEFERRED"]:
            for operation in ["DELETE FROM p WHERE id=2;", "UPDATE p SET id=5 WHERE id=2;", "DROP TABLE p;","DELETE FROM p;"]:
                for tx in ["","BEGIN;"]:
                    schema=f'CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE c(k INTEGER PRIMARY KEY,x INT DEFAULT 1 REFERENCES p(id) ON UPDATE {how} ON DELETE {how}{timing});'
                    insert='INSERT INTO p VALUES(1),(2); INSERT INTO c VALUES(1,2),(2,2),(3,NULL);'
                    yield how+str(int(bool(timing)))+operation+tx,[schema,insert,'PRAGMA foreign_keys=ON;',tx+operation,STATE,SHOW,'COMMIT;' if tx else '',STATE,SHOW],SHOW
    for deferred in [""," DEFERRABLE INITIALLY DEFERRED"]:
        for tx in ["","BEGIN;"]:
            for dml in ['INSERT INTO x VALUES(1);','INSERT INTO c VALUES(2,1);','INSERT INTO c VALUES(2,7);','UPDATE c SET k=8;','UPDATE c SET x=8;','UPDATE c SET x=7;','UPDATE c SET x=1;','INSERT INTO p VALUES(8);','INSERT INTO p VALUES(7);','DELETE FROM c;']:
                schema=f"CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE x(id); CREATE TABLE c(k INTEGER PRIMARY KEY, x REFERENCES p(id){deferred});"
                yield 'orphan'+str(int(bool(deferred)))+tx+dml,[schema,"INSERT INTO p VALUES(1); INSERT INTO c VALUES(1,7);","PRAGMA foreign_keys=ON;",tx+dml,STATE,SHOW,'COMMIT;' if tx else '',STATE],SHOW
    for noRow in [""," WITHOUT ROWID"]:
        for reverse in [False,True]:
            for fk in ["(x,y)","(y,x)",""]:
                for key in ["PRIMARY KEY(x,y)","UNIQUE(x,y)"] if not noRow else ["PRIMARY KEY(x,y)"]:
                    vals='(2,1)' if reverse else '(1,2)'
                    schema=f'CREATE TABLE p(x INT,y INT,{key}){noRow};CREATE TABLE c(x,y,FOREIGN KEY(x,y) REFERENCES p{fk} ON DELETE CASCADE);'
                    yield 'primary'+noRow+key+fk+vals,[schema,"PRAGMA foreign_keys=ON; INSERT INTO p VALUES(1,2);",f"INSERT INTO c VALUES{vals};",STATE,SHOW,"DELETE FROM p;",STATE,SHOW],SHOW
    for noRow in [""," WITHOUT ROWID"]:
        for side in ['c','d','']:
            setup=f"""CREATE TABLE p(a INTEGER PRIMARY KEY);
CREATE TABLE c(id INTEGER PRIMARY KEY,x REFERENCES p,y REFERENCES p){noRow};
CREATE TABLE d(id INTEGER PRIMARY KEY,x REFERENCES p,y REFERENCES p){noRow};
INSERT INTO c VALUES(3,53,54),(1,29,30),(4,1,NULL);
INSERT INTO d VALUES(3,NULL,4),(1,1,1);
PRAGMA foreign_keys=ON;"""
            check='PRAGMA foreign_key_check'+('('+side+')' if side else '')+';'
            yield 'ordering'+noRow+side,[setup,check],check
    for n in ('','BEGIN;'):
        for index in ("", "CREATE INDEX lookup ON c(x);"):
            for stmt in ["UPDATE c SET x=x;","UPDATE c SET x=5 WHERE id=2;","UPDATE c SET id=id;","UPDATE c SET x=5 WHERE id=1;"]:
                yield 'noop-'+n+str(int(bool(index)))+stmt,['CREATE TABLE c(id INTEGER PRIMARY KEY,x INTEGER);'+index,'INSERT INTO c VALUES(1,6),(2,5);',n+stmt,STATE,SHOW,'COMMIT;' if n else ''],SHOW
def cases():
    for name,lines,after in scripts():
        yield "rel-"+name,[compare.Step('\n'.join(lines)+'\n',stdin=True),compare.Step(after,('-quote','-header'))]

if __name__=='__main__':
    import reopen_check
    raise SystemExit(reopen_check.main('relation',cases(),'relation_compare-results.json'))
