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
int main(int argc,char **argv){
    if(argc!=2 || (strcmp(argv[1],"0") && strcmp(argv[1],"1")))return 2;
    int write = atoi(argv[1]);
    uint64_t total = 0;
    for(int test=0;test<40;test++){
        OK(sqlite3_open(":memory:",&db)); sql(schema);
        sqlite3_stmt *st=0;
        OK(sqlite3_prepare_v2(db,"INSERT INTO t VALUES(?1,?2,?3,?4)",-1,&st,NULL));
        uint64_t start=ns();
        for(int i=1;i<=128;i++){
            sql("BEGIN");
            if(write){
                OK(sqlite3_bind_int(st,1,i));
                OK(sqlite3_bind_int(st,2,21));
                OK(sqlite3_bind_int(st,3,75));
                OK(sqlite3_bind_text(st,4,"bound",-1,SQLITE_TRANSIENT));
                REQUIRE(sqlite3_step(st), SQLITE_DONE);
                OK(sqlite3_reset(st));
            }
            sql("COMMIT");
        }
        total+=ns()-start;
        OK(sqlite3_finalize(st));
        sqlite3_int64 sz=0; unsigned char *image=sqlite3_serialize(db,"main",&sz,0);
        if(!image||sz<=0)return 5;
        char filename[32]; snprintf(filename,sizeof(filename),"sample-%02d.db",test);
        save(filename,image,(size_t)sz);
        sqlite3_free(image);
        OK(sqlite3_close(db));
    }
    printf("%.1f\n",total/(40.*128));
    return 0;
}
