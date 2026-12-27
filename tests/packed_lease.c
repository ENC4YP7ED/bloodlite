/* Exercise prepared writes interrupted by other public operations. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static sqlite3 *db;
static void check(int code) {
    if(code!=SQLITE_OK) {fprintf(stderr,"%d %s\n",code,sqlite3_errmsg(db));exit(2);}
}
static void sql(const char *s){check(sqlite3_exec(db,s,0,0,0));}
static sqlite3_stmt *prepare(const char *s){
    sqlite3_stmt *st=NULL;
    check(sqlite3_prepare_v2(db,s,-1,&st,NULL));return st;
}
static void snapshot(const char *path){
    sqlite3_int64 length;
    unsigned char *image=sqlite3_serialize(db,"main",&length,0);
    FILE *f=fopen(path,"wb");
    if(!image||!f||length<1||fwrite(image,1,(size_t)length,f)!=(size_t)length||fclose(f))exit(3);
    sqlite3_free(image);
}
static void observe(sqlite3_stmt *st){
    int rc;
    while((rc=sqlite3_step(st))==SQLITE_ROW){
        for(int i=0;i<sqlite3_column_count(st);i++)
            printf("%d %lld ",sqlite3_column_type(st,i),(long long)sqlite3_column_int64(st,i));
        puts("");
    }
    if(rc!=SQLITE_DONE)exit(4);
    check(sqlite3_reset(st));
}
int main(int argc,char **argv){
    if(argc!=2)return 1;
    int opt=atoi(argv[1]), mode=opt%10, n=opt<10?16:opt<20?100:255;
    check(sqlite3_open(":memory:",&db));
    if(opt>=20)sql("PRAGMA page_size=512");
    sql("CREATE TABLE t(k INTEGER PRIMARY KEY,x INTEGER,y INTEGER,z TEXT)");
    sqlite3_stmt *a=prepare("INSERT INTO t VALUES(?1,?2,?3,?4)");
    sqlite3_stmt *b=prepare("INSERT INTO t VALUES(?,?,?,?)");
    sqlite3_stmt *p=prepare("SELECT y FROM t WHERE k=?1");
    sqlite3_stmt *sum=prepare("SELECT sum(x) FROM t");
    if(mode!=9)sql("BEGIN");
    for(int k=1;k<=n;k++){
        if(k==n/2){
            if(mode==0)sql("ROLLBACK; BEGIN");
            if(mode==1)sql("SAVEPOINT s; DELETE FROM t; ROLLBACK TO s; RELEASE s");
            if(mode==2)sql("COMMIT; BEGIN");
            if(mode==3)snapshot("middle.db");
            if(mode==4)sql("UPDATE t SET y=-12 WHERE k=1");
            if(mode==5)sql("PRAGMA query_only=ON");
            if(mode==6)sql("DELETE FROM t WHERE k=1");
            if(mode==7)check(sqlite3_clear_bindings(a));
            if(mode==8)sql("CREATE TABLE aux(m)");
        }
        sqlite3_stmt *w=mode==7 && (k/8)%2?b:a;
        check(sqlite3_bind_int(w,1,k));
        check(sqlite3_bind_int(w,2,k%9-2));
        if(k%17==0)check(sqlite3_bind_null(w,3));
        else check(sqlite3_bind_int(w,3,k%13==0?-45000:k*17));
        char label[64];memset(label,'A'+k%26,sizeof(label));
        check(sqlite3_bind_text(w,4,label,k%11==0?58:13,SQLITE_TRANSIENT));
        memset(label,'0',sizeof(label));
        int rc=sqlite3_step(w);
        printf("%d %d %d %lld %d %d %d\n",k,rc,sqlite3_extended_errcode(db),
            (long long)sqlite3_last_insert_rowid(db),sqlite3_changes(db),sqlite3_total_changes(db),
            sqlite3_get_autocommit(db));
        printf("reset %d\n",sqlite3_reset(w));
        if(mode==5 && k==n/2)sql("PRAGMA query_only=OFF");
        if(k%5==1){check(sqlite3_bind_int(p,1,k));observe(p);}
        if(k%7==3)observe(sum);
    }
    if(mode!=9)sql("COMMIT");
    check(sqlite3_finalize(sum));check(sqlite3_finalize(p));
    check(sqlite3_finalize(b));check(sqlite3_finalize(a));
    snapshot("after.db");
    check(sqlite3_close(db));return 0;
}
