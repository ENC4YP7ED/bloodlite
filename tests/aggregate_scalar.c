/* Validate lazy scalar conversion from current pages, including repeated
   reset, all-null columns and signed 64-bit bounds. */
#include "sqlite3.h"
#include <stdio.h>
#include <limits.h>
#include <stdlib.h>
typedef sqlite3_stmt St;
static void check(int rc,int expected,int line){
    if(rc!=expected){fprintf(stderr,"line %d, got %d expected %d\n",line,rc,expected);exit(1);}
}
#define REQUIRED(expr,rc) check((expr),(rc),__LINE__)
#define OK(expr) REQUIRED((expr),SQLITE_OK)
static void print_value(const void *p, int n){
    const unsigned char *data=p;
    printf(" %d ",n);
    if(!data)printf("NULL");
    for(int k=0;k<n;k++)printf("%02x",data[k]);
}
int main(void){
    static const char *sql[]={"SELECT sum(x) FROM t","SELECT min(x) FROM t","SELECT max(x) FROM t","SELECT count(x) FROM t","SELECT count(*) FROM t","SELECT sum(y) FROM t","SELECT count(y) FROM t"};
    static const sqlite3_int64 values[]={0,LLONG_MAX,LLONG_MIN,0,1,-1,9007199254740993LL,-9007199254740993LL};
    sqlite3 *db=0;
    St *prep=0,*st[7]={0};
    OK(sqlite3_open(":memory:",&db));
    OK(sqlite3_exec(db,"CREATE TABLE t(id INTEGER PRIMARY KEY,x INTEGER,y INTEGER)",0,0,0));
    OK(sqlite3_prepare_v2(db,"INSERT INTO t VALUES(?1,?2,?3)",-1,&prep,0));
    for(int f=0;f<7;f++)OK(sqlite3_prepare_v2(db,sql[f],-1,&st[f],0));
    OK(sqlite3_exec(db,"BEGIN",0,0,0));
    for(int i=0;i<8;i++){
        OK(sqlite3_bind_int(prep,1,i+1));
        if(i==0)OK(sqlite3_bind_null(prep,2));
        else OK(sqlite3_bind_int64(prep,2,values[i]));
        OK(sqlite3_bind_null(prep,3));
        REQUIRED(sqlite3_step(prep),SQLITE_DONE);
        OK(sqlite3_reset(prep));
        for(int f=0;f<7;f++)for(int k=0;k<4;k++){
            St *q=st[f];
            REQUIRED(sqlite3_step(q),SQLITE_ROW);
            printf("%d %d %d %d",i,f,k,sqlite3_column_type(q,0));
            if(k==0)printf(" %lld %a",(long long)sqlite3_column_int64(q,0),sqlite3_column_double(q,0));
            if(k==1){const void *p=sqlite3_column_text(q,0);print_value(p,sqlite3_column_bytes(q,0));}
            if(k==2){const void *p=sqlite3_column_blob(q,0);print_value(p,sqlite3_column_bytes(q,0));}
            if(k==3){const void *p=sqlite3_column_text16(q,0);print_value(p,sqlite3_column_bytes16(q,0));}
            puts("");
            if(k&1)REQUIRED(sqlite3_step(q),SQLITE_DONE);
            OK(sqlite3_reset(q));
        }
    }
    OK(sqlite3_exec(db,"COMMIT",0,0,0));
    OK(sqlite3_finalize(prep));
    for(int f=0;f<7;f++)OK(sqlite3_finalize(st[f]));
    sqlite3_int64 n=0;
    unsigned char *data=sqlite3_serialize(db,"main",&n,0);
    FILE *out=fopen("image.db","wb");
    if(!data || n<=0 || !out || fwrite(data,1,(size_t)n,out)!=(size_t)n || fclose(out))return 2;
    sqlite3_free(data);
    OK(sqlite3_close(db));
    return 0;
}
