/* Exercise prepared writes and point reads while other connections idle,
   close, and reopen. A deferred close must keep its cursor alive without
   leaking changes into a newly opened handle. Compare output and images. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>

enum { WIDTH=13, ROUNDS=32 };
typedef struct Session {
    sqlite3 *db;
    sqlite3_stmt *append, *read;
    int rows;
} Session;

static void check(int rc,int expected,int line){
    if(rc!=expected){
        fprintf(stderr,"line %d, received %d, expected %d\n",line,rc,expected);
        exit(1);
    }
}
#define REQUIRE(expr,rc) check((expr),(rc),__LINE__)
#define OK(expr) REQUIRE((expr),SQLITE_OK)
static void start(Session *p){
    p->rows=0;
    OK(sqlite3_open(":memory:",&p->db));
    OK(sqlite3_exec(p->db,"CREATE TABLE r(id INTEGER PRIMARY KEY,x INTEGER);",0,0,0));
    OK(sqlite3_prepare_v2(p->db,"INSERT INTO r VALUES(?1,?2)",-1,&p->append,0));
    OK(sqlite3_prepare_v2(p->db,"SELECT x FROM r WHERE id=?1",-1,&p->read,0));
    OK(sqlite3_exec(p->db,"BEGIN",0,0,0));
}
static void step(Session *p,int n){
    int id=++p->rows;
    OK(sqlite3_bind_int(p->append,1,id));
    OK(sqlite3_bind_int(p->append,2,n));
    REQUIRE(sqlite3_step(p->append),SQLITE_DONE);
    OK(sqlite3_reset(p->append));
    OK(sqlite3_bind_int(p->read,1,id));
    REQUIRE(sqlite3_step(p->read),SQLITE_ROW);
    REQUIRE(sqlite3_column_int(p->read,0),n);
    printf("%d %d %d %lld\n",id,n,sqlite3_total_changes(p->db),(long long)sqlite3_last_insert_rowid(p->db));
}
static void finish(Session *p,FILE *out,int replace){
    OK(sqlite3_finalize(p->append));
    OK(sqlite3_exec(p->db,"COMMIT",0,0,0));
    sqlite3_int64 bytes=0;
    unsigned char *image=sqlite3_serialize(p->db,"main",&bytes,0);
    if(!image || bytes<=0 || fwrite(image,1,(size_t)bytes,out)!=(size_t)bytes)exit(2);
    sqlite3_free(image);
    sqlite3_stmt *old=p->read;
    int expected=sqlite3_column_int(old,0);
    REQUIRE(sqlite3_close(p->db),SQLITE_BUSY);
    OK(sqlite3_close_v2(p->db));
    if(replace)start(p);
    REQUIRE(sqlite3_column_int(old,0),expected);
    REQUIRE(sqlite3_step(old),SQLITE_DONE);
    OK(sqlite3_finalize(old));
}
int main(void){
    Session sessions[WIDTH]={0};
    FILE *out=fopen("images.bin","wb");
    if(!out)return 2;
    for(int i=0;i<WIDTH;i++)start(&sessions[i]);
    for(int turn=0;turn<ROUNDS;turn++){
        for(int i=0;i<WIDTH;i++)step(&sessions[i],(turn+1)*100+i);
        for(int j=0;j<WIDTH;j++){
            int i=(turn+5*j)%WIDTH;
            Session *p=&sessions[i];
            REQUIRE(sqlite3_column_int(p->read,0),(turn+1)*100+i);
            if(turn==ROUNDS-1 || j==0)finish(p,out,turn<ROUNDS-1);
            else OK(sqlite3_reset(p->read));
        }
    }
    return fclose(out)!=0;
}
