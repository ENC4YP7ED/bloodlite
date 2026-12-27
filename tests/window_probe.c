/* Private protocol test. Check that incomplete requests cannot publish data. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bloodlite.h"

typedef struct { int64_t offset, size; } PointWindow;
extern int64_t bl_point_window(const uint8_t *,size_t,const uint8_t *,size_t,int64_t,
                               const int64_t *,size_t,uint8_t *,size_t,PointWindow *);
extern int64_t bl_point_window_eol(const uint8_t *,size_t,const uint8_t *,size_t,int64_t,
                                   const int64_t *,size_t,uint8_t *,size_t,PointWindow *,
                                   const uint8_t *,size_t);
int main(int argc,char **argv) {
    if (argc!=3 && argc!=4) return 2;
    FILE *f=fopen(argv[1],"rb");
    if (!f || fseek(f,0,SEEK_END)) return 3;
    long extent=ftell(f);
    uint8_t bytes[8192+4*4096], result[65536];
    int64_t offsets[4]={0};
    size_t count=0, len=0, n=strlen(argv[2]);
    const uint8_t *sql=(const uint8_t *)argv[2];
    PointWindow req={0,8192};
    memset(result,0xa5,sizeof(result));
    for (;;) {
        if(req.offset<0 || req.size<=0 || req.size>extent || req.offset>extent-req.size ||
           (uint64_t)req.size>sizeof(bytes)-len || fseek(f,(long)req.offset,SEEK_SET) ||
           fread(bytes+len,1,(size_t)req.size,f)!=(size_t)req.size) return 4;
        len+=(size_t)req.size;
        PointWindow test={0};
        if(bl_point_window(sql,n,bytes,len-1,extent,offsets,count,result,sizeof(result),&test)!=0 ||
           blood_last_trap_code()) return 5;
        if(count) {
            offsets[count-1]++;
            if(bl_point_window(sql,n,bytes,len,extent,offsets,count,result,sizeof(result),&test)!=0 ||
               blood_last_trap_code()) return 6;
            offsets[count-1]--;
        }
        for(size_t i=0;i<sizeof(result);i++) if(result[i]!=0xa5) return 7;
        int64_t status=argc==4
            ? bl_point_window_eol(sql,n,bytes,len,extent,offsets,count,result,sizeof(result),&req,
                                  (const uint8_t *)argv[3],strlen(argv[3]))
            : bl_point_window(sql,n,bytes,len,extent,offsets,count,result,sizeof(result),&req);
        if(blood_last_trap_code()) return 8;
        if(status==2) {
            if(req.size<0 || (uint64_t)req.size>sizeof(result) || !count) return 9;
            printf("ok %zu %zu\n",count,len);
            fwrite(result,1,(size_t)req.size,stdout);
            return 0;
        }
        for(size_t i=0;i<sizeof(result);i++) if(result[i]!=0xa5) return 10;
        if(status==0) {puts("fallback");return 0;}
        if(status!=1 || count==4) return 11;
        offsets[count++]=req.offset;
    }
}
