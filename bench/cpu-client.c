/* Identical benchmark client compiled against each public C header.
   Only the oracle process uses SQLite. No private implementation access. */
#define _POSIX_C_SOURCE 200809L
#include "sqlite3.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static sqlite3 *db;
static uint64_t ns(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) abort();
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
}
static uint64_t cpu_ns(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &now)) abort();
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
}
static void check(int result,int expected,int line) {
    if (result != expected) {
        fprintf(stderr,"unexpected code %d, expected %d at line %d: %s\n",result,expected,line,db ? sqlite3_errmsg(db) : "open error");
        exit(2);
    }
}
#define REQUIRE(x,c) check((x),(c),__LINE__)
#define OK(x) REQUIRE((x),SQLITE_OK)
static void sql(const char *s) {OK(sqlite3_exec(db,s,0,0,0));}
static void save(const char *name,const void *data,size_t bytes) {
    FILE *f=fopen(name,"wb");
    if(!f || fwrite(data,1,bytes,f)!=bytes || fclose(f)) abort();
}
static const char schema[]="CREATE TABLE t(k INTEGER PRIMARY KEY, bucket INTEGER, points INTEGER, label TEXT);";
static sqlite3_int64 fetch(sqlite3_stmt *stmt,int key,int bind) {
    if(bind) OK(sqlite3_bind_int(stmt,1,key));
    REQUIRE(sqlite3_step(stmt),SQLITE_ROW);
    sqlite3_int64 value=sqlite3_column_int64(stmt,0);
    REQUIRE(sqlite3_step(stmt),SQLITE_DONE);
    OK(sqlite3_reset(stmt));
    return value;
}
int main(int argc,char **argv){
    uint64_t cpu_start,cpu_stop;
    if(argc!=4) return 2;
    const char *kind=argv[1];
    int n=atoi(argv[2]), count=atoi(argv[3]);
    if(n<1||n>50000||count<1||count>50000) return 2;
    char *batch=malloc(128u*(size_t)n+512);
    sqlite3_int64 *results=calloc((size_t)count,sizeof(*results));
    if(!batch||!results) return 2;
    size_t off=(size_t)sprintf(batch,"INSERT INTO t VALUES ");
    for(int k=1;k<=n;k++)
        off+=(size_t)sprintf(batch+off,"(%d,%d,%d,'item-%06d')%c",k,k%20,k*37%1009,k,k<n?',':';');
    OK(sqlite3_open(":memory:",&db));
    sql(schema);
    int insert=!strcmp(kind,"insert"),bulk=!strcmp(kind,"bulk");
    sqlite3_stmt *stmt=0;
    uint64_t start,stop;
    if (insert||bulk) {
        if (count!=n) abort();
        if(insert) OK(sqlite3_prepare_v2(db,"INSERT INTO t VALUES(?1,?2,?3,?4)",-1,&stmt,NULL));
        char (*labels)[32]=calloc((size_t)n,32);
        if (!labels) abort();
        for(int i=0;i<n;i++) snprintf(labels[i],32,"item-%06d",i+1);
        cpu_start=cpu_ns();start=ns();
        sql("BEGIN");
        if(bulk) sql(batch);
        else for(int k=1;k<=n;k++) {
            OK(sqlite3_bind_int(stmt,1,k));
            OK(sqlite3_bind_int(stmt,2,k%20));
            OK(sqlite3_bind_int(stmt,3,k*37%1009));
            OK(sqlite3_bind_text(stmt,4,labels[k-1],-1,SQLITE_TRANSIENT));
            REQUIRE(sqlite3_step(stmt),SQLITE_DONE);
            OK(sqlite3_reset(stmt));
        }
        sql("COMMIT");
        stop=ns();cpu_stop=cpu_ns();
        if(stmt) OK(sqlite3_finalize(stmt));
        free(labels);
        OK(sqlite3_prepare_v2(db,"SELECT count(*) FROM t",-1,&stmt,NULL));
        results[0]=fetch(stmt,0,0);
        if(results[0]!=n) return 3;
        count=1;
    } else {
        const char *q=NULL;
        int bind=1;
        if(!strcmp(kind,"simple")) q="SELECT ?1";
        if(!strcmp(kind,"lookup")) q="SELECT points FROM t WHERE k=?1";
        if(!strcmp(kind,"sum")) {q="SELECT sum(points) FROM t";bind=0;}
        if(!strcmp(kind,"filtered")) q="SELECT sum(points) FROM t WHERE bucket=?1";
        if(!q) return 2;
        sql(batch);
        OK(sqlite3_prepare_v2(db,q,-1,&stmt,NULL));
        int filtered=!strcmp(kind,"filtered");
        (void)fetch(stmt,1,bind);
        cpu_start=cpu_ns();start=ns();
        for(int j=0;j<count;j++){
            int param=filtered ? j%20 : (j*97)%n+1;
            results[j]=fetch(stmt,param,bind);
        }
        stop=ns();cpu_stop=cpu_ns();
    }
    OK(sqlite3_finalize(stmt));
    sqlite3_int64 size=0;
    unsigned char *image=sqlite3_serialize(db,"main",&size,0);
    if(!image||size<=0) return 4;
    save("image.db",image,(size_t)size);
    sqlite3_free(image);
    save("rows.bin",results,(size_t)count*sizeof(*results));
    free(batch); free(results);
    OK(sqlite3_close(db));
    printf("%" PRIu64 " %" PRIu64 "\n",stop-start,cpu_stop-cpu_start);
    return 0;
}
