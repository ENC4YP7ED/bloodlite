/* Compile this client separately against each implementation. */
#include "sqlite3.h"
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
static void done(void *p){released++;free(p);}
static void demand(int got,int want,int line){
    if(got!=want){fprintf(stderr,"at %d: %d != %d %s\n",line,got,want,sqlite3_errmsg(db));exit(2);}
}
#define OK(x) demand((x),SQLITE_OK,__LINE__)
static sqlite3_stmt *prep(const char *sql){
    sqlite3_stmt *s=NULL;
    OK(sqlite3_prepare_v2(db,sql,-1,&s,NULL));
    printf("prepared %s |%d|%d|%d\n",sql,sqlite3_bind_parameter_count(s),sqlite3_column_count(s),sqlite3_stmt_isexplain(s));
    return s;
}
static void run(const char *sql){OK(sqlite3_exec(db,sql,NULL,NULL,NULL));}
static void trace(sqlite3_stmt *s){
    int rc;
    char *expanded=sqlite3_expanded_sql(s);
    printf("expanded %s\n",expanded);sqlite3_free(expanded);
    while((rc=sqlite3_step(s))==SQLITE_ROW){
        printf("row %d %d",sqlite3_stmt_busy(s),sqlite3_data_count(s));
        for(int i=0;i<sqlite3_column_count(s);i++){
            int kind=sqlite3_column_type(s,i);
            const unsigned char *p=sqlite3_column_text(s,i);
            int n=sqlite3_column_bytes(s,i);
            printf(" |%s %d %d ",sqlite3_column_name(s,i),kind,n);
            for(int j=0;j<n;j++)printf("%02x",p[j]);
        }
        puts("");
    }
    printf("stop %d %d %d %lld %d %d\n",rc,sqlite3_stmt_busy(s),sqlite3_changes(db),(long long)sqlite3_last_insert_rowid(db),sqlite3_total_changes(db),sqlite3_get_autocommit(db));
    printf("reset %d\n",sqlite3_reset(s));
}
static void complete(void){
    const char *heads[]={"",";"," ","/*x*/","-- head\n","EXPLAIN ","SELECT 42; ","CREATE ","CREATE TEMP ","CREATE TEMPORARY ","EXPLAIN CREATE ","CREATE /* ; */ TRIGGER tr AFTER INSERT ON r BEGIN ","CREATE TRIGGER tr BEFORE DELETE ON r BEGIN SELECT 1; "};
    const char *body[]={"","SELECT 1","'s;''it'","[x;]","\"end;\"","SELECT (","END"," TRIGGER a BEFORE INSERT ON r BEGIN SELECT 1","SELECT CASE WHEN x THEN y END","x\140a;b\140","select 1;/*a*/END","BEGIN; END","endless","/*"};
    const char *tail[]={""," ",";","; --x",";/*x*/",";/*x","; SELECT 1",";END;","; END /* comment */ ;",";\n--tail\n","; 'broken",";/*"};
    int n=0;
    for(size_t a=0;a<sizeof(heads)/sizeof(*heads);a++)
    for(size_t b=0;b<sizeof(body)/sizeof(*body);b++)
    for(size_t c=0;c<sizeof(tail)/sizeof(*tail);c++){
        char q[300];uint16_t w[300];
        int len=snprintf(q,sizeof(q),"%s%s%s",heads[a],body[b],tail[c]);
        for(int j=0;j<=len;j++)w[j]=(unsigned char)q[j];
        printf("complete %d %zu/%zu/%zu %d %d\n",++n,a,b,c,sqlite3_complete(q),sqlite3_complete16(w));
    }
}
int main(int argc,char **argv){
#ifdef _WIN32
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    if(argc!=2)return 3;
    OK(sqlite3_open(":memory:",&db));
    complete();
    run("CREATE TABLE r(k INTEGER PRIMARY KEY,x INT,y TEXT,b BLOB);BEGIN;");
    sqlite3_stmt *s=prep("INSERT INTO r VALUES(?1,?2,?3,?4)");
    const unsigned char le[]={0x41,0,0xe9,0,0x3d,0xd8,0x0d,0xdc,0,0};
    const unsigned char be[]={0,0x42,0,0xfc,0xd8,0x3d,0xdc,0x0d};
    for(int k=1;k<=192;k++){
        OK(sqlite3_bind_int(s,2,100));OK(sqlite3_bind_int(s,1,k));
        OK(sqlite3_bind_int64(s,2,k*73));
        if(k%3==0)OK(sqlite3_bind_text64(s,3,(const char*)be,sizeof(be),SQLITE_TRANSIENT,SQLITE_UTF16BE));
        if(k%3==1)OK(sqlite3_bind_text16(s,3,le,-1,SQLITE_STATIC));
        if(k%3==2)OK(sqlite3_bind_text64(s,3,"a'b",3,SQLITE_STATIC,SQLITE_UTF8));
        if(k%2==0)OK(sqlite3_bind_zeroblob64(s,4,7));
        else OK(sqlite3_bind_blob64(s,4,le,6,SQLITE_TRANSIENT));
        if(k==48 || k==100)trace(s);
        else {demand(sqlite3_step(s),SQLITE_DONE,__LINE__); OK(sqlite3_reset(s));}
    }
    OK(sqlite3_finalize(s));run("COMMIT");
    s=prep("SELECT k,x,y,b FROM r WHERE k=?1");
    for(int k=0;k<196;k++){
        if(k==20)run("SAVEPOINT old; UPDATE r SET x=-21 WHERE k=20;");
        if(k==22)run("ROLLBACK TO old; RELEASE old;");
        OK(sqlite3_bind_int(s,1,k));trace(s);
    }
    OK(sqlite3_bind_text(s,1,"0020",-1,SQLITE_STATIC));trace(s);
    OK(sqlite3_bind_null(s,1));trace(s);
    run("ALTER TABLE r ADD COLUMN z");
    OK(sqlite3_bind_int(s,1,16));trace(s);OK(sqlite3_finalize(s));
    s=prep("SELECT ?1 AS a, :b AS b, ?1 AS again");
    OK(sqlite3_bind_int(s,1,18)); OK(sqlite3_bind_double(s,2,2.5)); trace(s);
    OK(sqlite3_bind_int(s,1,2));OK(sqlite3_clear_bindings(s));trace(s);
    OK(sqlite3_bind_int(s,1,88));OK(sqlite3_reset(s));trace(s);
    char *owned=malloc(4);if(!owned)return 4;memcpy(owned,"xyz",4);
    OK(sqlite3_bind_text64(s,1,owned,3,done,SQLITE_UTF8));
    printf("released %d\n",released);
    OK(sqlite3_bind_int(s,1,123));trace(s);
    printf("released %d\n",released);
    OK(sqlite3_finalize(s));
    s=prep("SELECT ?2 AS a, ?1 AS b, ?2 AS again");
    const sqlite3_int64 values[]={0,1,-1,127,-129,9876543210LL,INT64_MAX,INT64_MIN,9007199254740993LL,42};
    for(int round=0;round<240;round++){
        OK(sqlite3_bind_int64(s,1,values[round%10]));
        if(round%4==0)OK(sqlite3_bind_null(s,2));
        else OK(sqlite3_bind_int64(s,2,values[round/2%10]));
        int rc=sqlite3_step(s);
        printf("proj %d %d %d %d %d %d %s",round,rc,sqlite3_errcode(db),sqlite3_error_offset(db),sqlite3_stmt_busy(s),sqlite3_data_count(s),sqlite3_errmsg(db));
        for(int i=0;i<3;i++){
            int kind=sqlite3_column_type(s,i);
            sqlite3_int64 value=sqlite3_column_int64(s,i);
            double f=sqlite3_column_double(s,i);
            int size=sqlite3_column_bytes(s,i);
            const unsigned char *t=sqlite3_column_text(s,i);
            printf(" | %d %lld %.0f %d %s",kind,(long long)value,f,size,t?(const char*)t:"nil");
        }
        if(round%7==0){
            char *sql=sqlite3_expanded_sql(s);printf(" | %s %d",sql,sqlite3_errcode(db));sqlite3_free(sql);
        }
        if(round%9==0){
            int misuse=sqlite3_bind_int(s,1,55);
            printf(" busy=%d %d %s",misuse,sqlite3_errcode(db),sqlite3_errmsg(db));
        }
        if(round%13==0)OK(sqlite3_clear_bindings(s));
        if(round%3!=0){
            rc=sqlite3_step(s);printf(" done=%d %d %s",rc,sqlite3_errcode(db),sqlite3_errmsg(db));
            if(round%5==1){
                rc=sqlite3_step(s);printf(" restart=%d %lld",rc,(long long)sqlite3_column_int64(s,1));
            }
        }
        rc=sqlite3_reset(s);printf(" reset=%d %d %s\n",rc,sqlite3_errcode(db),sqlite3_errmsg(db));
        if(round%17==0){OK(sqlite3_bind_text(s,1,"mixed",-1,SQLITE_STATIC));trace(s);}
    }
    OK(sqlite3_finalize(s));
    s=prep("SELECT x FROM r WHERE k=?1");
    for(int k=0;k<220;k++){
        if(k==21)run("BEGIN; UPDATE r SET x=-924000000003 WHERE k=21;");
        if(k==22)run("UPDATE r SET x='text' WHERE k=22;");
        if(k==23)run("UPDATE r SET x=NULL WHERE k=23;");
        if(k==24)run("ROLLBACK;");
        OK(sqlite3_bind_int(s,1,k));
        int rc=sqlite3_step(s);
        printf("live %d %d %d %d",k,rc,sqlite3_errcode(db),sqlite3_data_count(s));
        if(rc==SQLITE_ROW){
            int kind=sqlite3_column_type(s,0);
            sqlite3_int64 num=sqlite3_column_int64(s,0);
            const unsigned char *t=sqlite3_column_text(s,0);
            printf(" | %d %lld %s",kind,(long long)num,t?(const char*)t:"nil");
            if(k%2==0){
                rc=sqlite3_step(s);printf(" | %d %s",rc,sqlite3_errmsg(db));
            }
        }
        OK(sqlite3_reset(s));printf(" | %d\n",sqlite3_errcode(db));
    }
    OK(sqlite3_finalize(s));
    s=prep("SELECT ?1 AS a,?2 AS b");
    for(int k=0;k<32;k++){
        char label[32];int n=snprintf(label,sizeof label,"result-%d",k);
        OK(sqlite3_bind_text(s,1,label,n,SQLITE_TRANSIENT));
        OK(sqlite3_bind_text(s,2,label,k%2?n:0,SQLITE_TRANSIENT));
        memset(label,'x',sizeof label);
        demand(sqlite3_step(s),SQLITE_ROW,__LINE__);
        printf("copied %s %s\n",(const char*)sqlite3_column_text(s,0),(const char*)sqlite3_column_text(s,1));
        OK(sqlite3_reset(s));
    }
    OK(sqlite3_finalize(s));
    s=prep("EXPLAIN SELECT 1");OK(sqlite3_finalize(s));
    s=prep("EXPLAIN QUERY PLAN SELECT * FROM r");OK(sqlite3_finalize(s));
    sqlite3_int64 bytes=0;
    unsigned char *data=sqlite3_serialize(db,"main",&bytes,0);
    if(!data || bytes<=0)return 5;
    FILE *f=fopen(argv[1],"wb");if(!f)return 6;
    if(fwrite(data,1,(size_t)bytes,f)!=(size_t)bytes || fclose(f))return 7;
    sqlite3_free(data);OK(sqlite3_close(db));return 0;
}
