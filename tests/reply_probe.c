/* This is a private BloodLite host contract test, independent of SQLite. */
#include "bloodlite.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    bl_batch_info info;
    bl_status st;
    unsigned char out[48],err[256],db[16384];
} Call;

static int64_t request(Call *c,const char *sql,int enabled,size_t cap) {
    unsigned char empty=0;
    int64_t frame=0;
    bl_mount_info io={enabled,0};
    memset(c,0,sizeof *c);
    return bl_run_mounted((const uint8_t *)sql,strlen(sql),&empty,0,
                          c->out,cap,c->err,cap,c->db,cap,&c->st,0,&empty,0,&empty,0,&empty,0,
                          0,&frame,0,&empty,0,&c->info,&empty,0,&empty,0,&io);
}
static int64_t drain(Call *c) {
    return bl_take_reply(&c->info,c->out,sizeof c->out,c->err,sizeof c->err,c->db,sizeof c->db);
}
int main(void) {
    Call a,b,exact;
    const char *sql="CREATE TABLE t(k INTEGER PRIMARY KEY,x);INSERT INTO t VALUES(1,88);SELECT x FROM t;";
    assert(request(&exact,sql,1,1)==2);
    assert(request(&exact,"SELECT 123;",1,4)==0);
    assert(exact.st.stdout_n==4 && !memcmp(exact.out,"123\n",4));
    assert(request(&a,sql,4,1)==4);
    assert(a.st.stdout_n==3 && a.st.image_n==8192 && a.info.opened);
    assert(request(&b,"SELECT 'abc';",4,1)==4);
    assert(b.info.opened && b.info.opened!=a.info.opened);
    assert(drain(&b)==0 && !memcmp(b.out,"abc\n",4));
    assert(drain(&a)==0 && a.info.opened==1 && !memcmp(a.out,"88\n",3));
    assert(!memcmp(a.db,"SQLite format 3",16));
    assert(request(&a,"SELECT * FROM absent;",4,1)==4 && a.st.stderr_n>1);
    assert(drain(&a)==1 && strstr((const char *)a.err,"no such table"));
    for (int i=0;i<512;i++) {
        assert(request(&a,sql,4,1)==4);
        bl_batch_info stale=a.info;
        memset(a.out,0x77,sizeof a.out);
        assert(bl_take_reply(&a.info,a.out,3,a.err,0,a.db,8191)<0);
        assert(a.info.opened==0 && a.out[0]==0x77 && a.db[0]==0);
        assert(bl_take_reply(&stale,a.out,3,a.err,0,a.db,8192)<0);
        assert(stale.opened==0 && a.out[0]==0x77 && a.db[0]==0);
        assert(request(&b,"SELECT 12;",4,1)==4 && drain(&b)==0);
    }
    puts("512 rejected short copies, 512 stale replies and 512 subsequent drains passed");
    return 0;
}