/* This same C11 program is built separately for each database library. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <uchar.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
static sqlite3 *db;
static void check(int rc,int expected,int line){
    if(rc!=expected){fprintf(stderr,"line %d, status %d/%d: %s\n",line,rc,expected,sqlite3_errmsg(db));exit(2);}
}
#define OK(a) check((a),SQLITE_OK,__LINE__)
static void hex16(const void *p,int n){
    if(!p){printf("nil");return;}
    const unsigned char *s=p;
    if(n<0){n=0;while(s[n]||s[n+1])n+=2;}
    for(int j=0;j<n;j++)printf("%02x",s[j]);
}
static void dump(sqlite3_stmt *s){
    int n=sqlite3_column_count(s);
    printf("fields %d",n);
    for(int i=0;i<n;i++){
        printf(" | ");hex16(sqlite3_column_name16(s,i),-1);
        printf(":");hex16(sqlite3_column_decltype16(s,i),-1);
    }
    printf("\n");
    int rc;
    while((rc=sqlite3_step(s))==SQLITE_ROW){
        printf("data");
        for(int i=0;i<n;i++){
            int kind=sqlite3_column_type(s,i);
            const void *value=sqlite3_column_text16(s,i);
            int bytes=sqlite3_column_bytes16(s,i);
            printf(" | %d,%d,",kind,bytes);hex16(value,bytes);
        }
        printf("\n");
    }
    check(rc,SQLITE_DONE,__LINE__);
}
static void sql16(const char16_t *text,int len){
    sqlite3_stmt *s=NULL;
    const void *tail=NULL;
    int rc=sqlite3_prepare16_v3(db,text,len,0,&s,&tail);
    printf("prepare %d %d %d ",rc,tail?(int)((const unsigned char*)tail-(const unsigned char*)text):-1,sqlite3_error_offset(db));
    hex16(sqlite3_errmsg16(db),-1);printf("\n");
    if(s){dump(s);OK(sqlite3_finalize(s));}
}
int main(int argc,char **argv){
    if(argc!=2 || sizeof(char16_t)!=2)return 2;
#ifdef _WIN32
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    OK(sqlite3_open16(u":memory:",&db));
    sql16(u"PRAGMA encoding;",-1);
    sql16(u"CREATE TABLE r(id INTEGER PRIMARY KEY, \"café\" TEXT, n INT);",-1);
    sqlite3_stmt *ins=NULL,*s=NULL;
    OK(sqlite3_prepare16_v2(db,u"INSERT INTO r VALUES(?1,?2,?3)",-1,&ins,NULL));
    OK(sqlite3_exec(db,"BEGIN",NULL,NULL,NULL));
    const char16_t *names[]={u"hello",u"ß42",u"東京",u"\U0001f9ea",u"e\u0301",u"Δ",u"",u"'quoted'"};
    for(int i=1;i<=192;i++){
        OK(sqlite3_bind_int(ins,1,i));
        if(i%11==0)OK(sqlite3_bind_null(ins,2));
        else if(i%7==0)OK(sqlite3_bind_text16(ins,2,u"a\0b",6,SQLITE_TRANSIENT));
        else OK(sqlite3_bind_text16(ins,2,names[i%8],-1,SQLITE_STATIC));
        OK(sqlite3_bind_int(ins,3,-7*i));
        check(sqlite3_step(ins),SQLITE_DONE,__LINE__); OK(sqlite3_reset(ins));
    }
    OK(sqlite3_exec(db,"COMMIT",NULL,NULL,NULL));
    OK(sqlite3_finalize(ins));
    sql16(u"SELECT id,\"café\" AS \"Δ\",n FROM r ORDER BY id; SELECT 1;",-1);
    sql16(u"SELECT '\U0001f9ea' AS \"絵\", X'414243',NULL,12.5; SELECT 2;",-1);
    sql16(u"SELECT 34; SELECT 11",20);
    sql16(u"SELECT '\U0001f9ea'",-1);
    sql16(u"\ufeffSELECT 3; SELECT 4",-1);
    sql16(u"SELECT * FROM absent;",-1);
    sql16(u"SELECT 1 FROM;",-1);
    sql16(u"   -- blank",-1);
    OK(sqlite3_prepare16_v3(db,u"SELECT ?1 AS \"β\",?1 AS \"γ\"", -1,SQLITE_PREPARE_PERSISTENT,&s,NULL));
    for(int i=0;i<32;i++){
        if(i%5==1)OK(sqlite3_bind_null(s,1));
        else if(i%3==1)OK(sqlite3_bind_text16(s,1,names[i%8],-1,SQLITE_TRANSIENT));
        else OK(sqlite3_bind_int64(s,1,-1000000000LL*i));
        dump(s);OK(sqlite3_reset(s));
    }
    OK(sqlite3_finalize(s));
    OK(sqlite3_prepare_v2(db,"SELECT n FROM r WHERE id=?1",-1,&s,NULL));
    for(int i=0;i<12;i++){
        OK(sqlite3_bind_int(s,1,i));dump(s);OK(sqlite3_reset(s));
    }
    OK(sqlite3_finalize(s));
    sqlite3_int64 bytes=0;
    unsigned char *data=sqlite3_serialize(db,"main",&bytes,0);
    if(!data || bytes<=0)return 5;
    FILE *f=fopen(argv[1],"wb");if(!f)return 6;
    if(fwrite(data,1,(size_t)bytes,f)!=(size_t)bytes || fclose(f))return 7;
    sqlite3_free(data);OK(sqlite3_close(db));
    OK(sqlite3_open(":memory:",&db));
    sql16(u"SELECT X'414243',X'00',X'',X'c3a9',X'41004200',X'61';",-1);
    sql16(u"\ufeffSELECT '\U0001f600'; SELECT 2",-1);
    sql16(u"SELECT 13; /* second */ SELECT 21",-1);
    sql16(u"SELECT 99;",19);
    sql16(u"SELECT 19;\0SELECT 17;",42);
    sql16(u"SELECT 1 AS \"col\U0001f600\", 'ßé';",-1);
    OK(sqlite3_exec(db,"CREATE TABLE r(a TEXT); INSERT INTO r VALUES('東京')",NULL,NULL,NULL));
    sql16(u"SELECT * FROM r;",-1);
    OK(sqlite3_close(db));return 0;
}
