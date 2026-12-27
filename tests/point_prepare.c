/* Differential client for explicit-key point lookups over live and materialized rows.
 * Build this standalone against each tested public interface. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static sqlite3 *db;
static void check(int code, int expected, int line){
    if (code!=expected){
        fprintf(stderr,"%d at %d: %s\n",code,line,sqlite3_errmsg(db));
        exit(3);
    }
}
#define OK(v) check((v),SQLITE_OK,__LINE__)
static void sql(const char *s){OK(sqlite3_exec(db,s,0,0,0));}
static void image(const char *file){
    sqlite3_int64 length=0;
    unsigned char *p=sqlite3_serialize(db,"main",&length,0);
    FILE *f=fopen(file,"wb");
    if (!p || length<1 || !f || fwrite(p,1,(size_t)length,f)!=(size_t)length || fclose(f)) exit(4);
    sqlite3_free(p);
}
static void append(int n){
    sqlite3_stmt *w=NULL;
    OK(sqlite3_prepare_v2(db,"INSERT INTO t VALUES(?1,?2,?3)",-1,&w,0));
    sql("BEGIN");
    for(int k=1;k<=n;k++){
        OK(sqlite3_bind_int(w,1,k));
        if (k%4==0) OK(sqlite3_bind_null(w,2));
        else OK(sqlite3_bind_int(w,2,(k%11)-6));
        OK(sqlite3_bind_text(w,3,"a",-1,SQLITE_STATIC));
        check(sqlite3_step(w),SQLITE_DONE,__LINE__);
        OK(sqlite3_reset(w));
    }
    sql("COMMIT");
    OK(sqlite3_finalize(w));
}
static void meta(sqlite3_stmt *st){
    printf("columns %d readonly %d params %d\n",sqlite3_column_count(st),sqlite3_stmt_readonly(st),sqlite3_bind_parameter_count(st));
    for (int i=0;i<sqlite3_column_count(st);i++){
        const char *type=sqlite3_column_decltype(st,i);
        printf("name [%s] decl [%s]\n",sqlite3_column_name(st,i),type?type:"-");
    }
}
static void readback(sqlite3_stmt *st){
    int rc;
    while ((rc=sqlite3_step(st))==SQLITE_ROW){
        meta(st);
        for(int i=0;i<sqlite3_column_count(st);i++){
            int kind=sqlite3_column_type(st,i);
            const unsigned char *v=sqlite3_column_text(st,i);
            printf("value %d [%s]\n",kind,v?(const char*)v:"-");
        }
    }
    printf("step %d %s\n",rc,rc==SQLITE_DONE?"done":sqlite3_errmsg(db));
    printf("reset %d\n",sqlite3_reset(st));
}
int main(int argc, char **argv){
    if (argc!=5) return 2;
    OK(sqlite3_open(":memory:",&db));
    sql("CREATE TABLE t(id INTEGER PRIMARY KEY, x INTEGER, tag TEXT)");
    append(atoi(argv[1]));
    if (argv[2][0]) sql(argv[2]);
    image("before.db");
    const char *tail=NULL;
    sqlite3_stmt *st=NULL;
    int rc=sqlite3_prepare_v2(db,argv[3],-1,&st,&tail);
    printf("prepare %d consumed %ld\n",rc,(long)(tail-argv[3]));
    if (rc!=SQLITE_OK){
        printf("error %d %s\n",sqlite3_error_offset(db),sqlite3_errmsg(db));
    } else {
        meta(st);
        image("prepared.db");
        printf("sql [%s]\n", sqlite3_sql(st));
        int slot=sqlite3_bind_parameter_count(st);
        if (!slot) return 7;
        for(int i=1;i<=slot;i++){
            const char *name=sqlite3_bind_parameter_name(st,i);
            printf("name [%s]\n",name ? name : "");
        }
        OK(sqlite3_bind_int(st,slot,2));
        readback(st);
        OK(sqlite3_bind_int(st,slot,4));
        readback(st);
        OK(sqlite3_bind_int(st,slot,-7));
        readback(st);
        OK(sqlite3_bind_text(st,slot,"2",-1,SQLITE_STATIC));
        readback(st);
        OK(sqlite3_bind_null(st,slot));
        readback(st);
        OK(sqlite3_bind_int(st,slot,2));
        if (argv[4][0]) sql(argv[4]);
        readback(st);
        char *expanded=sqlite3_expanded_sql(st);
        printf("expanded [%s]\n",expanded?expanded:"-");
        sqlite3_free(expanded);
        OK(sqlite3_finalize(st));
    }
    image("after.db");
    OK(sqlite3_close(db));
    return 0;
}
