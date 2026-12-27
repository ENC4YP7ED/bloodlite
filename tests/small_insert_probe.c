/* Per-line native SQL probe. Build against each engine's own public API. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    sqlite3 *db=NULL;
    if(sqlite3_open(":memory:",&db)) return 1;
    char line[262144];
    while(fgets(line,sizeof(line),stdin)){
        const char *sql=line;
        while(*sql){
            sqlite3_stmt *st=NULL;
            const char *tail=NULL;
            int rc=sqlite3_prepare_v2(db,sql,-1,&st,&tail);
            printf("prepare=%d",rc);
            if(rc){printf(" %s\n",sqlite3_errmsg(db));break;}
            if(!st){puts(" empty");break;}
            printf(" consumed=%td parameters=%d readonly=%d sql=%s\n",
                   tail-sql,sqlite3_bind_parameter_count(st),sqlite3_stmt_readonly(st),sqlite3_sql(st));
            while((rc=sqlite3_step(st))==SQLITE_ROW){
                for(int i=0;i<sqlite3_column_count(st);i++){
                    const unsigned char *v=sqlite3_column_text(st,i);
                    printf("%s=%s\n",sqlite3_column_name(st,i),v?(const char*)v:"NULL");
                }
            }
            printf("step=%d changed=%d total=%d last=%lld %s\n",rc,
                   sqlite3_changes(db),sqlite3_total_changes(db),
                   (long long)sqlite3_last_insert_rowid(db),rc==SQLITE_DONE?"-":sqlite3_errmsg(db));
            printf("final=%d\n",sqlite3_finalize(st));
            if(rc!=SQLITE_DONE || !tail || tail<=sql) break;
            sql=tail;
        }
    }
    sqlite3_int64 length=0;
    unsigned char *image=sqlite3_serialize(db,"main",&length,0);
    FILE *f=fopen("out.db","wb");
    if(!image || !f || fwrite(image,1,(size_t)length,f)!=(size_t)length || fclose(f)) return 2;
    sqlite3_free(image);
    return sqlite3_close(db);
}
