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
/* Each sample times prepared writes, a subsequent query, fetching its
   result, serialization and shutdown. Test files are written afterwards. */
int main(int argc,char **argv){
    if(argc!=3) return 2;
    const char *what=argv[1];
    const int n=atoi(argv[2]);
    if(n<1||n>50000) return 2;
    char (*labels)[32]=calloc((size_t)n,32);
    if(!labels)return 3;
    for(int k=1;k<=n;k++) snprintf(labels[k-1],32,"item-%06d",k);
    int seek=!strcmp(what,"probe"), inter=!strcmp(what,"interleave");
    const char *read=(seek||inter)?"SELECT points FROM t WHERE k=?1":!strcmp(what,"count")?"SELECT count(*) FROM t":"SELECT sum(points) FROM t";
    const uint64_t start=ns();
    OK(sqlite3_open(":memory:",&db));
    sql(schema);
    sqlite3_stmt *insert=0,*query=0;
    OK(sqlite3_prepare_v2(db,"INSERT INTO t VALUES(?1,?2,?3,?4)",-1,&insert,NULL));
    if(inter) OK(sqlite3_prepare_v2(db,read,-1,&query,NULL));
    sql("BEGIN");
    sqlite3_int64 out[2]={0,0};
    for(int k=1;k<=n;k++){
        OK(sqlite3_bind_int(insert,1,k));
        OK(sqlite3_bind_int(insert,2,k%20));
        OK(sqlite3_bind_int(insert,3,k*37%1009));
        OK(sqlite3_bind_text(insert,4,labels[k-1],-1,SQLITE_TRANSIENT));
        REQUIRE(sqlite3_step(insert),SQLITE_DONE);
        OK(sqlite3_reset(insert));
        if(inter && k%7==0)out[0]+=fetch(query,k,1);
    }
    sql("COMMIT");
    OK(sqlite3_finalize(insert));
    const uint64_t after=ns();
    if(!query)OK(sqlite3_prepare_v2(db,read,-1,&query,NULL));
    out[1]=fetch(query,n/2+1,seek||inter);
    OK(sqlite3_finalize(query));
    const uint64_t fetched=ns();
    sqlite3_int64 size=0;
    unsigned char *image=sqlite3_serialize(db,"main",&size,0);
    if(!image||size<=0)return 4;
    OK(sqlite3_close(db));
    const uint64_t stop=ns();
    save("image.db",image,(size_t)size);
    sqlite3_free(image);
    save("rows.bin",out,sizeof(out));
    free(labels);
    printf("%" PRIu64 " %" PRIu64 " %" PRIu64 "\n",after-start,fetched-after,stop-start);
    return 0;
}
