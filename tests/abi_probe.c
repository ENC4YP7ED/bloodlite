/* Compile twice, once against each library. The executable never links both. */
#include "sqlite3.h"
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#define REQUIRE(c) do{ if(!(c)){fprintf(stderr,"failed at line %d\n",__LINE__);return 1;} }while(0)
static const char *nz(const char *s){return s?s:"-";}
static void hex(const void *p,int n){
    if(!p){printf("-");return;}
    putchar('<');
    for(int i=0;i<n;i++)printf("%02x",((const unsigned char*)p)[i]);
    putchar('>');
}
static void status(sqlite3 *d,const char *op,int rc){
    printf("%s %d #%d/%d @%d %s auto%d c%d/%lld t%d/%lld id%lld\n",op,rc,
        sqlite3_errcode(d),sqlite3_extended_errcode(d),sqlite3_error_offset(d),sqlite3_errmsg(d),
        sqlite3_get_autocommit(d),sqlite3_changes(d),sqlite3_changes64(d),
        sqlite3_total_changes(d),sqlite3_total_changes64(d),sqlite3_last_insert_rowid(d));
}
static void describe(sqlite3_stmt *s){
    printf("SQL[%s] ro%d n%d",sqlite3_sql(s),sqlite3_stmt_readonly(s),sqlite3_bind_parameter_count(s));
    for(int i=1;i<=sqlite3_bind_parameter_count(s);i++){
        const char *p=sqlite3_bind_parameter_name(s,i);
        printf(" [%s:%d]",nz(p),p?sqlite3_bind_parameter_index(s,p):0);
    }
    printf(" count%d",sqlite3_column_count(s));
    for(int i=0;i<sqlite3_column_count(s);i++)printf(" (%s:%s)",nz(sqlite3_column_name(s,i)),nz(sqlite3_column_decltype(s,i)));
    printf("\n");
}
static void row(sqlite3_stmt *s){
    printf("row %d %d",sqlite3_stmt_busy(s),sqlite3_data_count(s));
    for(int i=0;i<sqlite3_data_count(s);i++){
        int k=sqlite3_column_type(s,i);
        printf(" %d:%d/%lld/",k,sqlite3_column_int(s,i),sqlite3_column_int64(s,i));
        double f=sqlite3_column_double(s,i);uint64_t u;memcpy(&u,&f,8);
        printf("%016llx/",(unsigned long long)u);
        const void *p=k==SQLITE_BLOB?sqlite3_column_blob(s,i):(const void*)sqlite3_column_text(s,i);
        hex(p,sqlite3_column_bytes(s,i));
    }
    puts("");
}
static int each(void *state,int n,char **v,char **names){
    printf("callback");
    for(int i=0;i<n;i++)printf(" %s=%s",names[i],nz(v[i]));
    puts("");
    return state!=NULL;
}
static void execute(sqlite3 *d,const char *sql){
    char *m=NULL;int rc=sqlite3_exec(d,sql,NULL,NULL,&m);
    printf("batch %s %s\n",sql,nz(m));sqlite3_free(m);status(d,"exec",rc);
}
static int destroyed;
static void destructor(void *p){destroyed++;free(p);}
static void step(sqlite3 *d,sqlite3_stmt *s){
    int rc;
    do{
        rc=sqlite3_step(s);
        status(d,"step",rc);
        if(rc==SQLITE_ROW)row(s);
    }while(rc==SQLITE_ROW);
    printf("end %d %d\n",sqlite3_stmt_busy(s),sqlite3_data_count(s));
}
static void probe(sqlite3 *d,const char *sql){
    sqlite3_stmt *s=NULL;const char *tail=NULL;
    int rc=sqlite3_prepare_v2(d,sql,-1,&s,&tail);
    printf("input %s tail%td\n",sql,tail?tail-sql:-1);
    status(d,"prepare",rc);
    if(!s)return;
    describe(s);
    if(sqlite3_bind_parameter_count(s)){
        sqlite3_bind_text(s,1,"a'bc\0yo",7,SQLITE_STATIC);
        sqlite3_bind_blob(s,3,"\xff",1,SQLITE_STATIC);
        sqlite3_bind_double(s,4,1.0000000000000002);
        char *z=sqlite3_expanded_sql(s);printf("expanded %s\n",nz(z));sqlite3_free(z);
    }
    step(d,s);
    status(d,"finalize",sqlite3_finalize(s));
}
int main(int argc,char **argv){
#ifdef _WIN32
    _setmode(_fileno(stdout),_O_BINARY);
    _setmode(_fileno(stderr),_O_BINARY);
#endif
    REQUIRE(argc==2);
    sqlite3 *d=NULL,*other=NULL;
    REQUIRE(sqlite3_open(":memory:",&d)==SQLITE_OK);
    REQUIRE(sqlite3_open_v2(":memory:",&other,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE,NULL)==0);
    status(d,"open",0);
    execute(d,"CREATE TABLE r(a INTEGER PRIMARY KEY,b TEXT NOT NULL UNIQUE,c REAL,w BLOB, CHECK(c>=0));");
    execute(other,"CREATE TABLE q(x); insert into q values(4);");
    sqlite3_set_last_insert_rowid(d,42);
    status(d,"last",0);
    execute(d,"BEGIN IMMEDIATE");
    sqlite3_stmt *s=NULL;
    const char *sql="INSERT INTO r VALUES(?1,:tag,?3,@w) RETURNING a,b,c,w; SELECT 99";
    const char *tail=NULL;
    REQUIRE(sqlite3_prepare_v3(d,sql,-1,SQLITE_PREPARE_PERSISTENT,&s,&tail)==0 && s);
    describe(s);
    printf("tail %s\n",tail);
    REQUIRE(sqlite3_db_handle(s)==d && sqlite3_next_stmt(d,NULL)==s);
    unsigned char blob[]={0,255,1,128,29};
    for(int i=1;i<=192;i++){
        REQUIRE(sqlite3_bind_int(s,1,i)==SQLITE_OK);
        char label[32];int n=snprintf(label,sizeof(label),"O'Neil %d",i);
        if(i==17){label[n++]=0;label[n++]='X';}
        REQUIRE(sqlite3_bind_text(s,2,label,n,SQLITE_TRANSIENT)==0);
        REQUIRE(sqlite3_bind_double(s,3,(double)i/8)==0);
        if(i%3==0)REQUIRE(sqlite3_bind_zeroblob(s,4,i%9)==0);
        else REQUIRE(sqlite3_bind_blob(s,4,blob,sizeof(blob),SQLITE_TRANSIENT)==0);
        step(d,s);
        status(d,"reset",sqlite3_reset(s));
    }
    status(d,"clear",sqlite3_clear_bindings(s));
    status(d,"badbind",sqlite3_bind_null(s,55));
    status(d,"bind",sqlite3_bind_int64(s,1,INT64_MAX));
    step(d,s);status(d,"reset",sqlite3_reset(s));
    char *owner=malloc(7);memcpy(owner,"unused",7);
    REQUIRE(sqlite3_bind_text(s,2,owner,6,destructor)==0);
    REQUIRE(sqlite3_bind_null(s,2)==0 && destroyed==1);
    status(d,"final",sqlite3_finalize(s));
    execute(d,"SAVEPOINT a; DELETE FROM r WHERE a>=24; ROLLBACK TO a; RELEASE a; COMMIT;");
    execute(d,"CREATE INDEX ic ON r(c);");
    const char *list[]={" ; --a\n select ?1,?3,@a,?,:t,x'00',1+2; --tail",
    "select a,b,c,rowid from r where a<=2;","insert into r values(?,?,?,?) returning *,rowid",
    "select ?5,?,?6,?4,?005,?1,?01","  select ?0","select 1, missing from r;  select 2",
    "select * from bad","select from t","select 1+","  ;  ;   ","SELECT ?32767","select x from r",
    "select abc(1)","insert into r values(1,2)","select 1 @","SELECT 1 WHERE 0;",
    "select 3.125,-1.2e7,-9223372036854775808,9223372036854775807,x'0020',NULL,''",
    "SELECT :a,?1,:a, @ab, ?, $a::b(x);","SELECT '12.3abc','1e4','0x5',-1.0,1.25,1.0e-8",
    "SELECT a,b,c,w FROM r WHERE a=17","SELECT count(*),sum(c) FROM r",NULL};
    for(int i=0;list[i];i++)probe(d,list[i]);
    for(int extended=0;extended<2;extended++){
        REQUIRE(sqlite3_extended_result_codes(d,extended)==0);
        probe(d,"insert into r values(1,'one',1,NULL)");
        probe(d,"insert into r values(999,'O''Neil 3',1,NULL)");
        probe(d,"insert into r values(999,NULL,1,NULL)");
        probe(d,"insert into r values(999,'bad',-2,NULL)");
        probe(d,"insert into r values('bad','one',1,NULL)");
    }
    execute(other,"BEGIN;");
    REQUIRE(sqlite3_prepare_v2(other,"insert into q values (7),(8),(9) returning x",-1,&s,NULL)==0 && s);
    status(other,"pending",sqlite3_step(s));row(s);
    execute(other,"COMMIT");
    execute(other,"SAVEPOINT busy");
    status(other,"finish early",sqlite3_reset(s));
    execute(other,"COMMIT;");
    status(other,"final",sqlite3_finalize(s));
    execute(other,"CREATE TABLE checks(id INTEGER PRIMARY KEY, n INT NOT NULL UNIQUE) STRICT;");
    execute(other,"CREATE TRIGGER blocked BEFORE INSERT ON checks WHEN NEW.n=9 BEGIN SELECT RAISE(FAIL,'blocked'); END;");
    probe(other,"insert into checks values(10,9);");
    probe(other,"insert into checks values(12,'x');");
    probe(other,"insert into checks values(12,1) returning n;");
    probe(other,"insert into checks values(12,2);");
    probe(other,"insert into checks values(13,1);");
    execute(other,"PRAGMA foreign_keys=ON; CREATE TABLE child(k REFERENCES checks(id))");
    probe(other,"INSERT INTO child VALUES(14);");
    probe(other,"INSERT INTO child SELECT 12 RETURNING k;");
    probe(other,"PRAGMA journal_mode;");
    probe(other,"select * from q");
    probe(other,"select * from r");
    status(other,"close",0);
    REQUIRE(sqlite3_close(other)==0);
    status(d,"callback",sqlite3_exec(d,"select a,b from r where a<3; SELECT NULL as z;",each,NULL,NULL));
    status(d,"abort",sqlite3_exec(d,"select a from r;",each,d,NULL));
    REQUIRE(sqlite3_prepare_v2(d,"select ?1",-1,&s,NULL)==0 && s);
    REQUIRE(sqlite3_bind_int64(s,1,INT64_MIN)==0);
    step(d,s);step(d,s);
    REQUIRE(sqlite3_reset(s)==0);
    REQUIRE(sqlite3_step(s)==SQLITE_ROW);
    status(d,"busy",sqlite3_close(d));status(d,"final",sqlite3_finalize(s));
    sqlite3_int64 length=0;
    unsigned char *image=sqlite3_serialize(d,"main",&length,0);
    REQUIRE(image && length>0);
    FILE *f=fopen(argv[1],"wb");REQUIRE(f);
    REQUIRE(fwrite(image,1,(size_t)length,f)==(size_t)length && fclose(f)==0);
    sqlite3_free(image);
    printf("size %lld\n",length);
    REQUIRE(sqlite3_prepare_v2(d,"select 123",-1,&s,NULL)==0 && s);
    REQUIRE(sqlite3_close_v2(d)==0);
    step(d,s);REQUIRE(sqlite3_finalize(s)==0);
    REQUIRE(sqlite3_close(NULL)==0 && sqlite3_finalize(NULL)==0);
    return 0;
}
