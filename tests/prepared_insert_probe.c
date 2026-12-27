/* Compile and run independently against the pinned oracle and BloodLite. */
#include "sqlite3.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static sqlite3 *db;
static int released;
static void release(void *p){++released;free(p);}
static void demand(int got,int want,int line){
    if(got!=want){fprintf(stderr,"line %d, got %d expected %d: %s\n",line,got,want,sqlite3_errmsg(db));exit(2);}
}
#define EXPECT(f,code) demand((f),(code),__LINE__)
#define OK(f) EXPECT((f),SQLITE_OK)
static void sql(const char *s){OK(sqlite3_exec(db,s,NULL,NULL,NULL));}
static sqlite3_stmt *prepare(const char *s){
    sqlite3_stmt *stmt=NULL;
    OK(sqlite3_prepare_v2(db,s,-1,&stmt,NULL));
    return stmt;
}
static void counter(sqlite3_stmt *s){
    printf("%d %d %d %d %d %" PRId64 " %d %d %d\n",
        sqlite3_stmt_busy(s),sqlite3_errcode(db),sqlite3_extended_errcode(db),
        sqlite3_changes(db),sqlite3_total_changes(db),
        (int64_t)sqlite3_last_insert_rowid(db),sqlite3_get_autocommit(db),
        sqlite3_bind_parameter_count(s),released);
}
static void finish(sqlite3_stmt *s){
    EXPECT(sqlite3_step(s),SQLITE_DONE);
    counter(s);
    OK(sqlite3_reset(s));
    counter(s);
}
int main(int argc,char **argv){
#ifdef _WIN32
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    if(argc!=2)return 3;
    OK(sqlite3_open(":memory:",&db));
    sql("CREATE TABLE r(id INTEGER PRIMARY KEY,a INTEGER,b TEXT,c TEXT,d INTEGER);BEGIN");
    sqlite3_stmt *s=prepare("INSERT INTO r VALUES(?1,?2,?3,?4,?2)");
    const int64_t ints[]={INT64_MIN,-140737488355329LL,-140737488355328LL,-2147483649LL,-8388609,
        -32769,-129,-128,-1,0,1,2,127,128,32767,32768,8388607,8388608,2147483647,
        2147483648LL,140737488355327LL,140737488355328LL,INT64_MAX};
    const int widths[]={0,1,3,7,23,56,57,58,66,119,120,128};
    for(int i=0;i<192;i++){
        int64_t id=i<12?i-7:i<70?i+116:i<120?i+16313:i<180?i+2097031:
            i==191?INT64_MAX:INT64_C(72057594037927936)+i;
        if(i%40==0)OK(sqlite3_clear_bindings(s));
        OK(sqlite3_bind_int64(s,1,id));
        if(i%5!=1)OK(sqlite3_bind_int64(s,2,ints[i%(sizeof(ints)/sizeof(*ints))]));
        char text[130];
        int n=widths[i%12];
        memset(text,'a'+i%26,(size_t)n);
        if(n>0)text[n-1]='\'';
        if(i%3==0 && n>3)text[2]=0;
        if(i%11==0){
            char *owned=malloc(7);
            if(!owned)return 4;
            memcpy(owned,"hello!",7);
            OK(sqlite3_bind_text(s,3,owned,6,release));
        }else if(i%7!=2)OK(sqlite3_bind_text(s,3,text,n,SQLITE_TRANSIENT));
        if(i%8==0)OK(sqlite3_bind_null(s,4));
        else if(i%8==1)OK(sqlite3_bind_text(s,4,"λ文😀",-1,SQLITE_STATIC));
        else if(i%8!=3)OK(sqlite3_bind_text(s,4,text,n,SQLITE_TRANSIENT));
        memset(text,'!',sizeof(text));
        if(i==6||i==11||i==49){
            char *copy=sqlite3_expanded_sql(s);
            printf("sql %s\n",copy);
            sqlite3_free(copy);
        }
        finish(s);
        if(i==40){
            sql("SAVEPOINT older");
            OK(sqlite3_bind_int64(s,1,id+1));finish(s);
            sql("ROLLBACK TO older;RELEASE older");
        }
        if(i==55){
            EXPECT(sqlite3_step(s),SQLITE_CONSTRAINT);
            counter(s);
            EXPECT(sqlite3_reset(s),SQLITE_CONSTRAINT);
        }
    }
    OK(sqlite3_finalize(s));
    sql("COMMIT");
    printf("released %d\n",released);
    sqlite3_stmt *read=prepare("SELECT id,a,hex(b),hex(c),d FROM r ORDER BY id");
    int rc;
    while((rc=sqlite3_step(read))==SQLITE_ROW){
        for(int j=0;j<5;j++){
            const unsigned char *p=sqlite3_column_text(read,j);
            printf("%s|",p?(const char*)p:"NULL");
        }
        putchar('\n');
    }
    EXPECT(rc,SQLITE_DONE);
    OK(sqlite3_finalize(read));
    sqlite3_int64 bytes=0;
    unsigned char *image=sqlite3_serialize(db,"main",&bytes,0);
    if(!image || bytes<=0)return 5;
    FILE *f=fopen(argv[1],"wb");
    if(!f || fwrite(image,1,(size_t)bytes,f)!=(size_t)bytes || fclose(f))return 6;
    sqlite3_free(image);
    OK(sqlite3_close(db));
    return 0;
}
