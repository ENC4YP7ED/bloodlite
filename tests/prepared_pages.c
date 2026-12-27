/* Prepare before writes and reuse through schema and transaction changes.
 * Stream return codes, types and bytes. Images are adjacent test artifacts. */
#include "sqlite3.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef sqlite3_int64 I;
typedef sqlite3_stmt St;
static sqlite3 *db;
static St *add,*point,*pk,*fold[6];
static const I limits[] = {LLONG_MIN,-140737488355329LL,-140737488355328LL,-2147483649LL,-2147483648LL,-8388609,-8388608,-32769,-32768,-129,-128,-1,0,1,2,127,128,32767,32768,8388607,8388608,2147483647,2147483648LL,140737488355327LL,140737488355328LL,LLONG_MAX};
#define N ((int)(sizeof limits/sizeof *limits))
static void status(int rc){
    printf(" %d",rc);
    if(rc && rc!=SQLITE_DONE && rc!=SQLITE_ROW)
        printf(" [%d %s]",sqlite3_extended_errcode(db),sqlite3_errmsg(db));
}
static void sql(const char *s){
    printf("exec %s",s);
    status(sqlite3_exec(db,s,0,0,0));
    putchar('\n');
}
static St *prep(const char *s){
    St *p=0;
    printf("prepare %s",s);
    status(sqlite3_prepare_v2(db,s,-1,&p,0));
    puts("");
    return p;
}
static void run(St *p){
    int rc;
    if(!p){puts(" absent");return;}
    do{
        rc=sqlite3_step(p);
        status(rc);
        if(rc==SQLITE_ROW) for(int j=0;j<sqlite3_column_count(p);j++){
            int t=sqlite3_column_type(p,j);
            printf(" %d:",t);
            if(t==SQLITE_INTEGER) printf("%lld",(long long)sqlite3_column_int64(p,j));
            else if(t==SQLITE_FLOAT) printf("%a",sqlite3_column_double(p,j));
            else if(t!=SQLITE_NULL){
                const unsigned char *b=t==SQLITE_BLOB?sqlite3_column_blob(p,j):sqlite3_column_text(p,j);
                int n=sqlite3_column_bytes(p,j);
                for(int i=0;i<n;i++) printf("%02x",b[i]);
            }
        }
        if(rc==SQLITE_ROW) putchar('\n');
    }while(rc==SQLITE_ROW);
    printf(" reset");
    status(sqlite3_reset(p)); puts("");
}
static void image(const char *name){
    I n=0;
    unsigned char *bytes=sqlite3_serialize(db,"main",&n,0);
    printf("db %s %lld %d %d %d %lld\n",name,(long long)n,sqlite3_get_autocommit(db),sqlite3_changes(db),sqlite3_total_changes(db),(long long)sqlite3_last_insert_rowid(db));
    if(bytes && n>0){
        FILE *f=fopen(name,"wb");
        if(!f || fwrite(bytes,1,(size_t)n,f)!=(size_t)n || fclose(f)) exit(2);
    }
    sqlite3_free(bytes);
}
static void insert(I k,I v,int mode){
    char label[67];
    memset(label,'q',sizeof label);
    printf("add %lld",(long long)k);
    status(mode==6?sqlite3_bind_null(add,1):sqlite3_bind_int64(add,1,k));
    switch(mode){
        case 1: status(sqlite3_bind_null(add,2));break;
        case 2: status(sqlite3_bind_double(add,2,-0.125));break;
        case 3: status(sqlite3_bind_text(add,2,"1e2",-1,SQLITE_TRANSIENT));break;
        case 4: status(sqlite3_bind_blob(add,2,"x\0y",3,SQLITE_TRANSIENT));break;
        case 5: status(sqlite3_bind_text(add,2,"café",-1,SQLITE_TRANSIENT));break;
        default:status(sqlite3_bind_int64(add,2,v));
    }
    if(mode==7) label[2]=0;
    status(sqlite3_bind_text(add,3,label,mode==8?58:mode==7?57:10,SQLITE_TRANSIENT));
    memset(label,'x',sizeof label);
    run(add);
}
static void key(St *p,I k){
    printf("key %lld",(long long)k);status(sqlite3_bind_int64(p,1,k));run(p);
}
static void summary(void){
    for(int j=0;j<6;j++){printf("aggregate %d",j);run(fold[j]);}
}
/* Distinct column counts exercise both sides of the short-record path.
 * Mix integer widths, text lengths, reordered slots and repeated bindings.
 * Save the image before and after the transaction as well as a typed scan. */
static int packed_cases(int width,const char *op){
    const I numbers[]={-32769,-32768,-129,-128,-1,0,1,2,127,128,32767,32768,LLONG_MAX};
    const int lengths[]={0,1,2,3,4,5,6,7,8,11,57,58,64,65};
    int reorder=!strcmp(op,"reorder"), partial=!strcmp(op,"partial");
    int edge=!strcmp(op,"limits"), large=!strcmp(op,"large");
    char columns[512]="CREATE TABLE p(id INTEGER PRIMARY KEY";
    char stmt[512]="INSERT INTO p VALUES(?1";
    if(width<2 || width>9)return 2;
    for(int j=2;j<width;j++){
        sprintf(columns+strlen(columns),", i%d INT",j);
        sprintf(stmt+strlen(stmt),",?%d",reorder?width+1-j:j);
    }
    strcat(columns,", txt TEXT)");
    sprintf(stmt+strlen(stmt),",?%d)",reorder?2:width);
    if(edge || partial)sql("PRAGMA page_size=512");
    sql(columns);
    add=prep(stmt);
    sql("BEGIN");
    for(int i=0;i<196;i++){
        char label[67];
        memset(label,'a'+i%26,sizeof(label));
        int size=edge?lengths[i%14]:10+i%19;
        if(edge && i%5==0) label[4]=0;
        status(sqlite3_bind_int64(add,1,large?16287+i:i+1));
        for(int j=2;j<width;j++){
            if(partial && i && (i+j)%3)continue;
            I x=edge?numbers[(i+j)%13]:i%4==0?(i+j)&1:(i+19*j)%314-180;
            if(partial && i%11==0)status(sqlite3_bind_null(add,j));
            else status(sqlite3_bind_int64(add,j,x));
        }
        if(!partial || !i || i%4)
            status(sqlite3_bind_text(add,reorder?2:width,label,size,SQLITE_TRANSIENT));
        memset(label,'X',sizeof(label));
        run(add);
    }
    status(sqlite3_finalize(add));
    image("during.db");
    sql(!strcmp(op,"rollback")?"ROLLBACK":"COMMIT");
    image("after.db");
    St *scan=prep("SELECT * FROM p ORDER BY id");
    run(scan);
    status(sqlite3_finalize(scan));
    printf(" close %d\n",sqlite3_close(db));
    return 0;
}
#define CASE(x) (!strcmp(argv[1],x))
int main(int argc,char **argv){
    if(argc!=2) return 2;
    setbuf(stdout,0);
    status(sqlite3_open(":memory:",&db));puts("");
    if(!strncmp(argv[1],"packed-",7))return packed_cases(atoi(argv[1]+7),argv[1]+9);
    sql("CREATE TABLE t(k INTEGER PRIMARY KEY, p INTEGER, label TEXT)");
    add=prep("INSERT INTO t VALUES(?1,?2,?3)");
    point=prep("SELECT p FROM t WHERE k=?1");
    pk=prep("SELECT k FROM t WHERE k=?1");
    const char *qs[]={"SELECT count(*) FROM t","SELECT count(p) FROM t","SELECT min(p) FROM t","SELECT max(p) FROM t","SELECT sum(p) FROM t","SELECT max(k) FROM t"};
    for(int i=0;i<6;i++) fold[i]=prep(qs[i]);
    if(CASE("prefix")) sql("INSERT INTO t VALUES(-5,99,'cached'),(0,7,'prefix')");
    sql("BEGIN");
    if(CASE("replace_schema")){
        insert(1,11,0); key(point,1);
        sql("DROP TABLE t");
        sql("CREATE TABLE t(k INTEGER PRIMARY KEY,p TEXT,label TEXT)");
        insert(2,22,0);insert(3,33,0);key(point,2);
    }else if(CASE("second_writer")){
        St *other=prep("INSERT INTO t(p,label,k) VALUES(?2,?3,?1)");
        St *first=add;
        for(int i=1;i<=128;i++){
            add=(i%2)?first:other; insert(i,i,0);
        }
        add=first;
        status(sqlite3_finalize(other));key(point,64);
    }else if(CASE("page_boundary")){
        for(int i=1;i<=880;i++){
            insert(i,i,7);
            if(i%71==0){key(point,i);summary();}
        }
    }else if(CASE("negative_auto")){
        insert(-7,-77,0);insert(0,0,6);insert(0,0,6);key(point,-6);
    }else if(CASE("outlier")){
        for(int i=1;i<=500;i++)insert(i*2,i,0);
        insert(163,2048,0);key(point,163);insert(202,-8,0);insert(1001,500,0);
    }else if(CASE("mixed_reuse")){
        for(int i=1;i<=9;i++)insert(i,i,-1);
        key(point,1);insert(10,0,4);key(point,10);insert(11,11,0);key(point,11);
        status(sqlite3_bind_text(point,1,"10",-1,SQLITE_TRANSIENT));run(point);
        status(sqlite3_bind_double(point,1,11.0));run(point);key(point,10);key(point,11);
    }else if(CASE("reprepare")){
        insert(1,11,0);
        sql("ALTER TABLE t ADD COLUMN extra INTEGER DEFAULT 24");
        insert(2,22,0);key(point,1);summary();
    }else if(CASE("active_read")){
        insert(1,11,0);status(sqlite3_bind_int(point,1,1));
        status(sqlite3_step(point));printf(" busy %d\n",sqlite3_stmt_busy(point));
        insert(2,22,0);summary();
        status(sqlite3_reset(point));status(sqlite3_clear_bindings(point));run(point);
    }else if(CASE("limits") || CASE("signed")){
        for(int i=0;i<N;i++) insert(CASE("signed")?limits[i]:i,limits[i],0);
        for(int i=0;i<N;i++) key(point,CASE("signed")?limits[i]:i);
    }else if(CASE("mixed")){
        for(int i=0;i<18;i++) insert(i+1,i*123,i%9);
    }else if(CASE("out_of_order")){
        I k[]={9,4,36,0,-12,9,38,1};
        for(int i=0;i<8;i++) insert(k[i],i,0);
    }else if(CASE("reset")){
        insert(1,99,0);
        run(add); /* duplicate PK, then reuse the same bindings */
        status(sqlite3_bind_int(add,1,2));run(add);
        status(sqlite3_clear_bindings(add));run(add);
        insert(4,44,0);
    }else if(CASE("overflow")){
        insert(1,LLONG_MAX,0);insert(2,1,0);
    }else if(CASE("schema")){
        insert(1,-100,0);
        sql("CREATE INDEX ti ON t(p)");
        insert(2,-200,0);key(point,2);summary();
        sql("DROP INDEX ti");
        insert(3,0,0);
    }else if(CASE("savepoint")){
        insert(1,100,0);sql("SAVEPOINT s");insert(2,200,0);summary();
        sql("ROLLBACK TO s");key(point,2);summary();sql("RELEASE s");insert(2,42,0);
    }else if(CASE("update")){
        insert(1,-9,0); insert(2,80,0);sql("UPDATE t SET p=10 WHERE k=1");
        key(point,1);sql("DELETE FROM t WHERE k=2");key(point,2);insert(3,99,0);
    }else{
        int n=CASE("split") || CASE("prefix") || CASE("rollback")?720:16;
        for(int i=1;i<=n;i++) insert(i,i%43-21,CASE("nulls")?1:0);
        for(int i=0;i<=n+1;i++) key(point,i);
    }
    key(pk,1);key(point,1);key(point,-5);key(point,999999);
    summary();image("during.db");
    sql(CASE("rollback")?"ROLLBACK":"COMMIT");
    summary();key(point,1);key(point,511);image("after.db");
    St *scan=prep("SELECT k,p,label FROM t ORDER BY k");run(scan);
    status(sqlite3_finalize(scan));status(sqlite3_finalize(add));
    status(sqlite3_finalize(point));status(sqlite3_finalize(pk));
    for(int i=0;i<6;i++) status(sqlite3_finalize(fold[i]));
    printf(" close %d\n",sqlite3_close(db));
    return 0;
}
