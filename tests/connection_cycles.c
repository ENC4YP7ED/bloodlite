/* Repeatedly reclaim native connections while an independent statement
   remains alive. Cross two 65,535-slot handle generations in one process. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>

static void check(int rc, int expected, int cycle, int line){
    if(rc!=expected){
        fprintf(stderr,"connection cycle %d at line %d returned %d, expected %d\n",cycle,line,rc,expected);
        exit(1);
    }
}
#define REQUIRE(expr,rc) check((expr),(rc),i,__LINE__)
#define OK(expr) REQUIRE((expr),SQLITE_OK)
int main(void){
    int i=0;
    sqlite3 *live=0;
    sqlite3_stmt *sentinel=0;
    OK(sqlite3_open(":memory:",&live));
    OK(sqlite3_prepare_v2(live,"SELECT ?1",-1,&sentinel,0));
    for(i=1;i<=131072;i++){
        sqlite3 *db=0;
        OK(sqlite3_open(":memory:",&db));
        if((i%4096)==0){
            sqlite3_stmt *pending=0;
            OK(sqlite3_prepare_v2(db,"SELECT 1",-1,&pending,0));
            REQUIRE(sqlite3_close(db),SQLITE_BUSY);
            OK(sqlite3_close_v2(db));
            REQUIRE(sqlite3_step(pending),SQLITE_ROW);
            REQUIRE(sqlite3_column_int(pending,0),1);
            OK(sqlite3_finalize(pending));
            OK(sqlite3_bind_int(sentinel,1,i));
            REQUIRE(sqlite3_step(sentinel),SQLITE_ROW);
            REQUIRE(sqlite3_column_int(sentinel,0),i);
            OK(sqlite3_reset(sentinel));
        }else{
            OK(sqlite3_close(db));
        }
    }
    OK(sqlite3_finalize(sentinel));
    OK(sqlite3_close(live));
    puts("131072 connection cycles passed");
    return 0;
}
