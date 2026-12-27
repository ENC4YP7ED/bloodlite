"""Black-box statement/transaction semantics, including error paths and file reopens."""
import compare

STATE='SELECT changes(),total_changes(),last_insert_rowid();'
SHOW='SELECT * FROM t ORDER BY id; SELECT * FROM log ORDER BY rowid;'
BASE="CREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT UNIQUE); CREATE TABLE log(v);"
def scripts():
    for clause in ['UNIQUE','NOT NULL','CHECK(x<5)']:
        vals={'UNIQUE':'(2),(1),(3)','NOT NULL':'(2),(NULL),(3)','CHECK(x<5)':'(2),(7),(3)'}[clause]
        for how in ['IGNORE','FAIL','ABORT','ROLLBACK','REPLACE']:
            for schema in [False,True] if clause!='CHECK(x<5)' else [False]:
                tag=clause.split('(')[0].replace(' ','-').lower()+'-'+how.lower()+'-'+('schema' if schema else 'stmt')
                spec=clause+(' ON CONFLICT '+how if schema else '')
                ins='INSERT'+('' if schema else ' OR '+how)
                yield tag,[f'CREATE TABLE t(id INTEGER PRIMARY KEY,x INTEGER {spec}); CREATE TABLE log(v);',
                           'BEGIN; INSERT INTO t(x) VALUES(1); SAVEPOINT sp;',
                           f'{ins} INTO t(x) VALUES{vals} RETURNING *;',STATE,SHOW,
                           'RELEASE sp;','COMMIT;',STATE],SHOW
    for how in ['ABORT','FAIL','ROLLBACK','IGNORE']:
        for op in ['INSERT','UPDATE','DELETE']:
            for phase in ['BEFORE','AFTER']:
                for action in ['direct','expression'] if how!='IGNORE' else ['direct']:
                    tag='-'.join((how,op,phase,action)).lower()
                    row='OLD' if op=='DELETE' else 'NEW'
                    msg="'blocked'" if action=='direct' else "'blocked ' || "+row+".id"
                    arg=how if how=='IGNORE' else how+', '+msg
                    pre="" if op=='INSERT' else "INSERT INTO t VALUES(1,'one'),(2,'two'),(3,'three');"
                    sql={'INSERT':"INSERT INTO t VALUES(1,'one'),(2,'two'),(3,'three')",
                         'UPDATE':"UPDATE t SET x=x||'!'",'DELETE':'DELETE FROM t'}[op]
                    trig=f"CREATE TRIGGER tr {phase} {op} ON t WHEN {row}.id=2 BEGIN INSERT INTO log VALUES('hit'); SELECT RAISE({arg}); INSERT INTO log VALUES('late'); END;"
                    yield tag,[BASE+pre,trig,"BEGIN; INSERT INTO log VALUES('begin'); SAVEPOINT sp;",
                               sql+' RETURNING *;',STATE,SHOW,'RELEASE sp;','COMMIT;',STATE,SHOW],SHOW
    for how in ['ABORT','FAIL','IGNORE','ROLLBACK']:
        for phase in ['BEFORE','AFTER']:
            arg=how if how=='IGNORE' else how+",'halt'"
            yield 'conditional-'+how+'-'+phase,[BASE,f"CREATE TRIGGER tr {phase} INSERT ON t BEGIN SELECT RAISE({arg}) WHERE NEW.id=2; END;",
                "INSERT INTO t VALUES(1,'one'),(2,'two'),(3,'three');",STATE,SHOW],SHOW
    for outer in ['SAVEPOINT outer;', 'BEGIN;']:
        for deferred in ['DEFERRABLE INITIALLY DEFERRED','']:
            for switch in ['','PRAGMA defer_foreign_keys=ON;']:
                for recover in ['ROLLBACK;', 'INSERT INTO p VALUES(1); COMMIT;', 'ROLLBACK TO child; COMMIT;']:
                    tag='fk-'+outer.split()[0]+str(int(bool(deferred)))+str(int(bool(switch)))+'-'+recover.split(';')[0]
                    check='PRAGMA foreign_key_check; SELECT * FROM c; SELECT * FROM p;'
                    end='COMMIT;' if outer=='BEGIN;' else 'RELEASE outer;'
                    yield tag,["PRAGMA foreign_keys=ON; CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE c(x REFERENCES p(id) "+deferred+");",
                               outer+switch+'SAVEPOINT child;', 'INSERT INTO c VALUES(1);',STATE,'PRAGMA defer_foreign_keys;',end,
                               check,recover,STATE,'PRAGMA defer_foreign_keys;',check],check
    for statement in ["ROLLBACK TO a;","ROLLBACK TRANSACTION abc TO SAVEPOINT a;","RELEASE a;","RELEASE SAVEPOINT b;","ROLLBACK TRANSACTION abc;","COMMIT TRANSACTION abc;","END TRANSACTION abc;","ROLLBACK TO missing;","RELEASE missing;"]:
        yield 'named-'+statement,[BASE,'BEGIN TRANSACTION abc; SAVEPOINT a; INSERT INTO log VALUES(11); SAVEPOINT b; SAVEPOINT a; INSERT INTO log VALUES(12);',
            statement,SHOW,'RELEASE b;','ROLLBACK TO a;',SHOW,'COMMIT;'],SHOW
    for mode in ('on','off'):
        for what in ["INSERT INTO t VALUES(1,'a');", 'SELECT * FROM absent;', "INSERT OR FAIL INTO t VALUES(2,'b'),(3,'a');"]:
            yield "shell-"+mode+'-'+what,[BASE,'.changes '+mode,"INSERT INTO t VALUES(1,'a');",what,"INSERT INTO t VALUES(4,'d');",STATE,SHOW],SHOW
    for mode in ('OFF','ON','FAST'):
        for index in ("", "CREATE INDEX ix ON t(x DESC);"):
            base=f"PRAGMA secure_delete={mode}; CREATE TABLE t(id INTEGER PRIMARY KEY,x TEXT UNIQUE); CREATE TABLE log(v);"+index
            for k,stmt in enumerate(["DELETE FROM t RETURNING *;","DELETE FROM t WHERE id>0;","DELETE FROM t WHERE id>0 RETURNING *;",
                    "INSERT OR REPLACE INTO t(x) VALUES('d'),('a'),('e');","REPLACE INTO t(x) VALUES('a'),('c'),('d'),('d'),('e');",
                    "REPLACE INTO t VALUES(4,'d'),(1,'x'),(2,'z');"]):
                yield f'row-order-{mode}-{int(bool(index))}-{k}',[base,"INSERT INTO t(x) VALUES('a'),('c'),('b');",stmt,STATE,SHOW],SHOW
    for how in ['ROLLBACK','ABORT','FAIL','IGNORE']:
        arg=how if how=='IGNORE' else how+",printf('bad %d', NEW.id)"
        for phase in ('BEFORE','AFTER'):
            yield 'case-'+how+'-'+phase,[BASE,f"CREATE TRIGGER tr {phase} INSERT ON t BEGIN SELECT CASE WHEN NEW.id=2 THEN RAISE({arg}) ELSE 'ok' END; END;",
                "BEGIN;","INSERT INTO t VALUES(1,'a'),(2,'b'),(3,'c');",STATE,'COMMIT;',SHOW],SHOW
        for key in ('0','1'):
            yield 'first-hit-'+how+'-'+key,[BASE,f"CREATE TRIGGER tr BEFORE INSERT ON t WHEN NEW.id={key} BEGIN SELECT RAISE({arg}); END;",
                    "INSERT INTO t VALUES(0,'first'),(1,'second');",STATE,SHOW],SHOW
        yield 'outside-'+how,[BASE,"SELECT RAISE("+("IGNORE" if how=="IGNORE" else how+",'msg'")+");",STATE],SHOW
    for act in ['ABORT','FAIL','ROLLBACK','IGNORE']:
        for op in ['INSERT','UPDATE']:
            prep="CREATE TABLE t(id INTEGER PRIMARY KEY ON CONFLICT "+act+",x TEXT); CREATE TABLE log(v);"
            stmt={"INSERT":"INSERT INTO t VALUES(4,'d'),(2,'e'),(6,'f');","UPDATE":"UPDATE t SET id=CASE WHEN id=1 THEN 4 WHEN id=2 THEN 3 ELSE 5 END;"}[op]
            yield 'pk-'+act+'-'+op,[prep,"BEGIN; INSERT INTO t VALUES(1,'a'),(2,'b'),(3,'c');",stmt,STATE,SHOW,'COMMIT;'],SHOW
    for clause in ['',' DEFERRABLE INITIALLY DEFERRED']:
        for tx in ['','BEGIN;']:
            for data in ['(5)','(1),(5)','(5),(2)']:
                check='SELECT * FROM c; PRAGMA foreign_key_check;'
                yield 'child-fk-'+clause+tx+data,["PRAGMA foreign_keys=ON; CREATE TABLE p(id INTEGER PRIMARY KEY); CREATE TABLE c(x REFERENCES p(id)"+clause+");", "INSERT INTO p VALUES(1),(2);",tx+'INSERT INTO c VALUES'+data+';',STATE,check,'COMMIT;'],check
def cases():
    for name,lines,after in scripts():
        yield "txn-"+name,[compare.Step('\n'.join(lines)+'\n',stdin=True),compare.Step(after,('-quote','-header'))]

if __name__=='__main__':
    import reopen_check
    raise SystemExit(reopen_check.main('transaction',cases(),'transactions-results.json'))
