/* Shared test client. The callback-free transcript precedes the raw, unmodified
 * in-memory database so the harness can compare each channel independently.
 * Modes 0/1 use fixed-column affinities, 2/3 use mixed row types. Odd modes
 * supply explicit rowids crossing negative, one-, two- and three-byte keys.
 */
#include "sqlite3.h"
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define ok(x) do {int r=(x);if(r!=SQLITE_OK){fprintf(stderr,"line %d, rc=%d %s\n",__LINE__,r,sqlite3_errmsg(db));return 2;}}while(0)
static sqlite3_int64 edges[]={-9223372036854775807LL,-140737488355329LL,-2147483649LL,-8388609,-32769,-32768,-129,-128,-1,0,1,2,127,128,255,32767,32768,8388607,2147483648LL,140737488355328LL,9223372036854775807LL};
static int lens[]={0,1,2,4,7,8,9,10,12,16,31,56,57,58,63,64,65};
int main(int argc,char**argv){
 if(argc!=6)return 10;
#ifdef _WIN32
 _setmode(_fileno(stdout),_O_BINARY);
#endif
 int rows=atoi(argv[4]),repeat=atoi(argv[5]);
 int cols=atoi(argv[1]),mode=atoi(argv[2]),width=atoi(argv[3]);
 if(cols<1||cols>32||mode<0||mode>3||rows<1||rows>100000||width<512||width>65536)return 11;
 sqlite3 *db=0; sqlite3_stmt *s=0;
 char sql[1024],prep[1024];
 ok(sqlite3_open(":memory:",&db));
 int z=sprintf(sql,"PRAGMA page_size=%d; CREATE TABLE q(",width);
 int p=sprintf(prep,"INSERT INTO q VALUES(");
 for(int j=0;j<cols;j++){
   z+=sprintf(sql+z,"%sc%d%s",j?",":"",j,(mode&1 && j==0)?" INTEGER PRIMARY KEY":"");
   p+=sprintf(prep+p,"%s?%d",j?",":"",cols-j);
 }
 strcpy(sql+z,");BEGIN");strcpy(prep+p,")");
 ok(sqlite3_exec(db,sql,0,0,0));ok(sqlite3_prepare_v2(db,prep,-1,&s,0));
 for(int i=1;i<=rows;i++){
   for(int j=0;j<cols;j++){
     int k=cols-j;
     if(j==0 && (mode&1)){
        int base=i<=5?-90000:i<230?0:i<340?15999:900000;
        ok(sqlite3_bind_int64(s,k,base+i));continue;
     }
     int sequence=mode>=2?(i%7):(j==cols-1?1:0);
     if(sequence==1 || sequence==2 || sequence==6){
       char text[100];memset(text,'A'+(i+j)%26,sizeof text);
       int n=mode<2?8+(i%48):lens[(i+2*j)%17];
       if(i%4==0 && n>=3){text[0]=(char)0xe2;text[1]=(char)0x82;text[2]=(char)0xac;}
       if(i%9==0 && n>=2)text[1]=0;
       ok(sqlite3_bind_text(s,k,text,n,SQLITE_TRANSIENT));memset(text,0,sizeof text);
     } else if(sequence==3) {ok(sqlite3_bind_null(s,k));}
     else if(sequence==4) {ok(sqlite3_bind_int64(s,k,edges[(i+j)%21]));}
     else if(sequence==5) {ok(sqlite3_bind_int(s,k,(i+j)%2));}
     else ok(sqlite3_bind_int(s,k, ((i*j*37+j)%32768) - (i%2?128:0)));
   }
   int rc=sqlite3_step(s);if(rc!=SQLITE_DONE){fprintf(stderr,"step %d: %s\n",i,sqlite3_errmsg(db));return 4;}
   ok(sqlite3_reset(s));
   printf("%d %lld %d\n",i,(long long)sqlite3_last_insert_rowid(db),sqlite3_total_changes(db));
 }
 if(repeat){
   int step=sqlite3_step(s);
   int reset=sqlite3_reset(s);
   printf("repeat %d %d %lld %d\n",step,reset,(long long)sqlite3_last_insert_rowid(db),sqlite3_total_changes(db));
   if(step!=SQLITE_CONSTRAINT||reset!=SQLITE_CONSTRAINT)return 6;
 }
 ok(sqlite3_exec(db,"COMMIT",0,0,0));ok(sqlite3_finalize(s));
 sqlite3_int64 n=0; unsigned char *image=sqlite3_serialize(db,"main",&n,0);
 if(!image||n<=0)return 5;
 if(fwrite(image,1,(size_t)n,stdout)!=(size_t)n)return 7;
 sqlite3_free(image);
 ok(sqlite3_close(db));return 0;
}
