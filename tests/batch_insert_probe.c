/* Build this client once per engine using its own public header and library. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static sqlite3 *db;
static int report(void *p,int n,char **v,char **names){
    (void)p;
    for(int i=0;i<n;++i) printf("%s=%s\n",names[i],v[i]?v[i]:"NULL");
    return 0;
}
static void status(int rc){
    printf("%d|%d|%d|%lld|%d|%s\n",rc,sqlite3_changes(db),sqlite3_total_changes(db),
           (long long)sqlite3_last_insert_rowid(db),sqlite3_get_autocommit(db),
           rc==0 || rc==SQLITE_DONE ? "-" : sqlite3_errmsg(db));
}
static void sql(const char *text){
    char *err=NULL;
    int rc=sqlite3_exec(db,text,report,NULL,&err);
    status(rc);
    sqlite3_free(err);
}
static sqlite3_stmt *prepare(const char *text){
    sqlite3_stmt *st=NULL;
    const char *tail=NULL;
    int rc=sqlite3_prepare_v2(db,text,-1,&st,&tail);
    status(rc);
    if(!st) abort();
    printf("%s|%s|%d|%d\n",sqlite3_sql(st),tail,sqlite3_bind_parameter_count(st),sqlite3_stmt_readonly(st));
    return st;
}
static void step(sqlite3_stmt *st){
    status(sqlite3_step(st));
    printf("reset=%d\n",sqlite3_reset(st));
}
int main(void){
    if(sqlite3_open(":memory:",&db)) return 1;
    sql("CREATE TABLE t(k INTEGER PRIMARY KEY, v TEXT NOT NULL, x INT);");
    sqlite3_stmt *st=prepare(" /*leading*/ INSERT INTO t VALUES (NULL,'first',1), (NULL,'it''s;λ',2); SELECT 3;");
    step(st);
    step(st);
    sql("BEGIN; SAVEPOINT x;");
    step(st);
    sql("ROLLBACK TO x; RELEASE x; COMMIT;");
    step(st);
    sqlite3_finalize(st);
    st=prepare("INSERT INTO t VALUES(7,'pending',8),(8,'late',10),(9,'last',11);");
    sql("INSERT INTO t VALUES(9,'taken',0);");
    step(st);
    sql("SELECT * FROM t ORDER BY k;");
    sql("DELETE FROM t WHERE k=9;");
    step(st);
    sqlite3_finalize(st);
    sql("INSERT INTO t VALUES(NULL,'discard',NULL),(20,NULL,4);");
    sql("INSERT INTO t VALUES(10,'wrong',1),(11,0);");
    sql("INSERT INTO t VALUES(11,'short');");
    sql("INSERT INTO t VALUES(11,'syntax',3),(12,'bad',);");
    sql("INSERT INTO t VALUES(11,'a',1),(12,'b',2) RETURNING k;");
    sql("INSERT INTO t VALUES(NULL,'t',TRUE),(NULL,'f',FALSE);");
    sql("CREATE TABLE m(k INTEGER PRIMARY KEY, x TEXT);");
    st=prepare("INSERT INTO m VALUES(1,'a'),(2,'b')");
    sql("ALTER TABLE m ADD COLUMN n INT;");
    step(st);
    sqlite3_finalize(st);
    sql("CREATE TABLE u(k INTEGER PRIMARY KEY, x TEXT);");
    st=prepare("INSERT INTO u VALUES(NULL,'a'),(NULL,'b')");
    sql("CREATE TRIGGER tr AFTER INSERT ON u BEGIN UPDATE u SET x=upper(NEW.x) WHERE k=NEW.k;END;");
    step(st);
    sqlite3_finalize(st);
    sql("SELECT * FROM u ORDER BY k; SELECT * FROM t ORDER BY k;");
    sql("PRAGMA integrity_check;");
    sqlite3_int64 length=0;
    unsigned char *image=sqlite3_serialize(db,"main",&length,0);
    FILE *f=fopen("out.db","wb");
    if(!image || !f || fwrite(image,1,(size_t)length,f)!=(size_t)length || fclose(f)) return 2;
    sqlite3_free(image);
    return sqlite3_close(db);
}
