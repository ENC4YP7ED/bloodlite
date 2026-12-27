/* Independent public API differential probe. Each NUL-delimited input record
   starts with an operation byte. SQL text, including newlines, is unmodified. */
#include "sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static sqlite3 *db;
static sqlite3_stmt *st;
static int image;
static void text(const char *v){
    if (!v) {putchar('-');return;}
    putchar('"');
    for (const unsigned char *p=(const unsigned char *)v;*p;p++) printf("%02x",*p);
    putchar('"');
}
static int save(void){
    char path[40];
    sqlite3_int64 bytes=0;
    unsigned char *v=sqlite3_serialize(db,"main",&bytes,0);
    if(!v || bytes<=0) return 1;
    snprintf(path,sizeof(path),"state-%03d.db",image++);
    FILE *f=fopen(path,"wb");
    if(!f || fwrite(v,1,(size_t)bytes,f)!=(size_t)bytes || fclose(f)) return 1;
    sqlite3_free(v);
    return 0;
}
static void state(int rc,char *message){
    printf("%d %d %d %d %d %d %d %lld %lld %lld ",rc,sqlite3_errcode(db),
           sqlite3_extended_errcode(db),sqlite3_error_offset(db),sqlite3_get_autocommit(db),
           sqlite3_changes(db),sqlite3_total_changes(db),
           (long long)sqlite3_changes64(db),(long long)sqlite3_total_changes64(db),
           (long long)sqlite3_last_insert_rowid(db));
    text(sqlite3_errmsg(db));
    putchar(' ');
    text(message);
}
int main(void){
    char input[1048576];
    int op,step=0;
    if(sqlite3_open(":memory:",&db)!=SQLITE_OK) return 2;
    while ((op=getchar())!=EOF){
        size_t n=0;
        int b,rc=-1;
        char *error=NULL;
        while((b=getchar())!=0){
            if (b==EOF || n+1>=sizeof(input)) return 3;
            input[n++]=(char)b;
        }
        input[n]=0;
        printf("%d %c ",++step,op);
        switch(op){
            case 'x': rc=sqlite3_exec(db,input,NULL,NULL,&error);break;
            case 'z': rc=sqlite3_exec(db,input,NULL,NULL,NULL);break;
            case 'e': rc=sqlite3_extended_result_codes(db,atoi(input));break;
            case 'p':
                if(st) return 4;
                rc=sqlite3_prepare_v2(db,input,-1,&st,NULL);
                break;
            case 'b':
                if(!st) return 5;
                rc=sqlite3_bind_int(st,1,atoi(input));
                break;
            case 's':
                if(!st) return 6;
                rc=sqlite3_step(st);
                break;
            case 'r':
                if(!st) return 7;
                rc=sqlite3_reset(st);
                break;
            case 'f':
                if(!st) return 8;
                rc=sqlite3_finalize(st);
                st=NULL;
                break;
            case '@':
                if(save())return 9;
                puts("image");
                continue;
            default: return 10;
        }
        state(rc,error);
        sqlite3_free(error);
        if(op=='s' && rc==SQLITE_ROW){
            for(int i=0;i<sqlite3_column_count(st);i++){
                printf(" %d:",sqlite3_column_type(st,i));
                text((const char *)sqlite3_column_text(st,i));
            }
        }
        putchar('\n');
    }
    if(st) return 11;
    return sqlite3_close(db);
}
