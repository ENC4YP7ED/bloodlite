#include "sqlite3.h"
#include <stdio.h>
#include <string.h>
int main(void){
 sqlite3 *db=0; sqlite3_stmt *p=0;
 if(sqlite3_open(":memory:",&db)||sqlite3_exec(db,"CREATE TABLE r(a INTEGER PRIMARY KEY,b TEXT,c INTEGER,d TEXT)",0,0,0)||sqlite3_prepare_v2(db,"INSERT INTO r VALUES(?3,?1,?4,?2)",-1,&p,0))return 2;
 for(int i=1;i<=128;i++){
    char text[100];memset(text,'x',sizeof text);
    if(i==1||i%4==0) sqlite3_bind_text(p,2,text,i%66,SQLITE_TRANSIENT);
    if(i%3==0)sqlite3_bind_text(p,1,"a''b",-1,SQLITE_TRANSIENT);
    else sqlite3_bind_text(p,1,text,i%67,SQLITE_TRANSIENT);
    memset(text,'y',sizeof text);
    if(i%5==1)sqlite3_bind_int64(p,4,(sqlite3_int64)i*999999999);
    sqlite3_bind_int(p,3,i%9?i:1);
    if(i%3==0){char* q=sqlite3_expanded_sql(p);if(!q)return 3;puts(q);sqlite3_free(q);}
    printf("%d ",sqlite3_step(p));printf("%d\n",sqlite3_reset(p));
 }
 sqlite3_finalize(p);
 sqlite3_int64 n=0;unsigned char* b=sqlite3_serialize(db,"main",&n,0);
 if(!b)return 4;fwrite(b,1,(size_t)n,stdout);sqlite3_free(b);return sqlite3_close(db);
}
