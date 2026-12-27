/* BloodLite native ABI adapter. All engine state stays in a Blood-owned box. */
#include "sqlite3.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef int64_t I;
typedef struct Frame {
    I action,handle,slot,kind,n,arg;
    double number;
    I now,rc,extended,offset,used,params,cols,readonly,autocommit,last,changes,total;
} Frame;
typedef struct Cell {
    unsigned char *data;
    I len,kind,integer;
    double number;
    int blob_native;
} Cell;
typedef struct DirectValue { I kind,integer; double number; } DirectValue;
typedef struct Projection { size_t slot; Cell cell; unsigned char text[24]; } Projection;
extern I bl_append(uint64_t,I,const I *,size_t,const unsigned char *,size_t,Frame *);
extern I bl_key(uint64_t,I,I,DirectValue *);
extern I bl_project(I,I,DirectValue *);
extern I bl_integer_text(I,unsigned char *,size_t);
typedef struct Param {
    void *owner;
    sqlite3_destructor_type destroy;
    I kind,integer;
    double number;
} Param;
struct sqlite3_stmt {
    sqlite3 *db;
    sqlite3_stmt *next;
    I id;
    char *sql, **params, **names, **types;
    size_t np,nc;
    int readonly,row,stepped,explain,scalar_aggregate;
    size_t dirty,limit,key_slot;
    Cell *cells;
    Param *life;
    I *bindings;
    unsigned char *texts;
    Projection *projection;
    Projection integer_key;
    int local;
    void **wide_names,**wide_types,**wide_cells;
    size_t *wide_sizes;
};
struct sqlite3 {
    uint64_t owner;
    int oom,extended,zombie,visible;
    I seq;
    Frame frame;
    sqlite3_stmt *first,*current;
    const void *input;
    I input_len;
    char *message;
    void *wide_error;
    void *output;
};
extern uint64_t bl_create(void);
extern I bl_release(uint64_t);
extern I bl_invoke(uint64_t,uint64_t,Frame *,const void *,size_t);
static void *copybuf(const void *src,size_t n) {
    char *p=malloc(n+1);
    if(p){ if(n)memcpy(p,src,n); p[n]=0; }
    return p;
}
static void put(sqlite3 *d,char **dst,const void *src,size_t n){
    if(*dst && strlen(*dst)==n && (!n || !memcmp(src,*dst,n)))return;
    char *p=copybuf(src,n);
    if(!p){ d->oom=1;return; }
    free(*dst);*dst=p;
}
static int reserve(char ***list,size_t *count,size_t need){
    if(need<=*count)return 1;
    char **p=realloc(*list,need*sizeof(*p));
    if(!p)return 0;
    memset(p+*count,0,(need-*count)*sizeof(*p));
    *list=p;*count=need;return 1;
}
static void free_strings(void ***array,size_t n){
    if(!*array)return;
    for(size_t i=0;i<n;++i)free((*array)[i]);
    free(*array);*array=NULL;
}
static void clear_wide_cells(sqlite3_stmt *s){
    if(s->wide_cells)free_strings(&s->wide_cells,s->nc);
    free(s->wide_sizes);s->wide_sizes=NULL;
}
static void clear_cells(sqlite3_stmt *s){
    if(s->wide_cells)clear_wide_cells(s);
    if(s->cells)for(size_t i=0;i<s->nc;i++)free(s->cells[i].data);
    free(s->cells);s->cells=NULL;s->row=0;
}
static void clear_names(sqlite3_stmt *s){
    free_strings(&s->wide_names,s->nc);free_strings(&s->wide_types,s->nc);
    for(size_t i=0;i<s->nc;i++){ free(s->names[i]);free(s->types[i]); }
    free(s->names);free(s->types);s->names=s->types=NULL;s->nc=0;
}
static int columns(sqlite3_stmt *s,size_t n){
    if(s->nc==n)return 1;
    char **a=calloc(n,sizeof(char*)), **b=calloc(n,sizeof(char*));
    if(n && (!a || !b)){ free(a);free(b);return 0; }
    clear_cells(s);clear_names(s);s->names=a;s->types=b;s->nc=n;return 1;
}
static void release_param(Param *p){
    Param old=*p;*p=(Param){0};
    if(old.owner && old.destroy && old.destroy!=SQLITE_TRANSIENT)old.destroy(old.owner);
}
static void drop(sqlite3_stmt *s){
    clear_cells(s);clear_names(s);free(s->sql);
    for(size_t i=0;i<s->np;i++){free(s->params[i]);if(s->life)release_param(s->life+i);}
    free(s->bindings);
    free(s->params);free(s->life);free(s->projection);free(s);
}

I bl_next_bind(uint64_t ctx,Frame *f){
    sqlite3_stmt *s=((sqlite3 *)(uintptr_t)ctx)->current;
    while(s->dirty<s->limit){
        size_t i=s->dirty++;
        Param *p=s->life+i;
        if(!p->kind)continue;
        f->slot=(I)i+1;f->kind=p->kind;f->arg=p->kind==SQLITE_INTEGER && s->bindings?s->bindings[2*i+1]:p->integer;
        f->number=p->number;
        if(p->kind==SQLITE_TEXT){
            sqlite3 *d=s->db;
            d->input=p->owner;
            d->input_len=f->n=p->integer;
        }
        p->kind=0;
        return 1;
    }
    s->dirty=s->limit=0;
    return 0;
}
void bl_input(uint64_t ctx,void *dst,size_t n){
    sqlite3 *d=(sqlite3 *)(uintptr_t)ctx;
    if(n && d->input && n==(size_t)d->input_len)memcpy(dst,d->input,n);
}
void bl_send(uint64_t ctx,I field,I slot,I kind,I integer,double number,const void *data,size_t n){
    sqlite3 *d=(sqlite3 *)(uintptr_t)ctx;
    sqlite3_stmt *s=d->current;
    size_t i=(size_t)slot;
    if(d->oom)return;
    if(field==0){ put(d,&d->message,data,n);return; }
    if(field==6 || field==7){
        d->output=copybuf(data,n);
        if(!d->output)d->oom=1;
        return;
    }
    if(!s){d->oom=1;return;}
    if(field==3){put(d,&s->sql,data,n);return;}
    if(field==4){
        if(!reserve(&s->params,&s->np,i+1)){d->oom=1;return;}
        put(d,&s->params[i],data,n);return;
    }
    if(field==8){if(!columns(s,i))d->oom=1;return;}
    if(i>=s->nc){d->oom=1;return;}
    if(field==9){
        if(!s->projection)s->projection=calloc(s->nc,sizeof(Projection));
        if(!s->projection){d->oom=1;return;}
        s->projection[i].slot=(size_t)integer;
        return;
    }
    if(field==1){
        if(s->wide_names && (!s->names[i] || strlen(s->names[i])!=n || memcmp(s->names[i],data,n))){
            free(s->wide_names[i]);s->wide_names[i]=NULL;
        }
        put(d,&s->names[i],data,n);return;
    }
    if(field==2){
        if(s->wide_types && (!s->types[i] || strlen(s->types[i])!=n || !n || memcmp(s->types[i],data,n))){
            free(s->wide_types[i]);s->wide_types[i]=NULL;
        }
        if(n)put(d,&s->types[i],data,n);
        else {free(s->types[i]);s->types[i]=NULL;}
        return;
    }
    if(!s->cells)s->cells=calloc(s->nc,sizeof(Cell));
    if(!s->cells){d->oom=1;return;}
    Cell *c=s->cells+i;
    c->blob_native=field==10;
    c->kind=kind;c->integer=integer;c->number=number;c->len=(I)n;
    if(kind!=SQLITE_NULL && !(c->data=copybuf(data,n)))d->oom=1;
}
static int invoke(sqlite3 *d,sqlite3_stmt *s,Frame f,const void *input){
    if(!d || f.n<0 || (f.n && !input))return SQLITE_MISUSE;
    if(f.n>1000000000)return SQLITE_TOOBIG;
    struct timespec ts={0};
    timespec_get(&ts,TIME_UTC);
    f.now=(I)ts.tv_sec*1000+ts.tv_nsec/1000000;
    /* Borrow input through this synchronous call. The same slice can
     * carry copied transient text for a request without a SQL argument. */
    size_t input_size=(size_t)f.n;
    if(s){
        f.handle=s->id;
        /* Locally fulfilled rows have no live cursor on the Blood side. */
        if(f.action==3 || f.action==4)f.arg=s->stepped;
        if((f.action==2 || f.action==7) && s->limit){
            f.params=1;
            const Param *last=s->life+s->limit-1;
            if(last->kind==SQLITE_TEXT){
                input=last->owner;input_size=(size_t)last->integer;
                f.used=(I)s->limit;
            }
        }
    }
    if(f.action!=7 && f.action!=8 && f.action!=9 && f.action!=10 && f.action!=6)d->visible=0;
    d->current=s;d->frame=f;d->input=input;d->input_len=f.n;d->oom=0;
    int ok=(int)bl_invoke(d->owner,(uint64_t)(uintptr_t)d,&d->frame,input,input_size);
    d->current=NULL;d->input=NULL;
    if(d->frame.rc)d->visible=0;
    return !ok?SQLITE_MISUSE:d->oom?SQLITE_NOMEM:(int)d->frame.rc;
}
static int simple(sqlite3_stmt *s,I op){
    return s?invoke(s->db,s,(Frame){.action=op},NULL):SQLITE_MISUSE;
}
int sqlite3_open_v2(const char *file,sqlite3 **out,int flags,const char *vfs){
    if(!out)return SQLITE_MISUSE;
    *out=NULL;
    sqlite3 *d=calloc(1,sizeof(*d));
    if(!d)return SQLITE_NOMEM;
    d->owner=bl_create();
    if(!d->owner){free(d);return SQLITE_NOMEM;}
    *out=d;d->frame.autocommit=1;d->frame.offset=-1;
    if(vfs || (!(flags&SQLITE_OPEN_MEMORY) && file && *file && strcmp(file,":memory:")))
        return invoke(d,NULL,(Frame){.action=13},NULL);
    return SQLITE_OK;
}
int sqlite3_open(const char *file,sqlite3 **out){
    return sqlite3_open_v2(file,out,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE,NULL);
}
int sqlite3_close(sqlite3 *d){
    if(!d)return SQLITE_OK;
    if(d->first)return invoke(d,NULL,(Frame){.action=11},NULL);
    if(!bl_release(d->owner))return SQLITE_MISUSE;
    free(d->wide_error);free(d->message);free(d->output);free(d);return SQLITE_OK;
}
int sqlite3_close_v2(sqlite3 *d){
    if(d && d->first){d->zombie=1;return SQLITE_OK;}
    return sqlite3_close(d);
}

int sqlite3_prepare_v3(sqlite3 *d,const char *sql,int n,unsigned flags,sqlite3_stmt **out,const char **tail){
    if(!out)return SQLITE_MISUSE;
    *out=NULL;
    if(!d || d->zombie || !sql || (flags & ~SQLITE_PREPARE_PERSISTENT))return SQLITE_MISUSE;
    sqlite3_stmt *s=calloc(1,sizeof(*s));
    if(!s)return SQLITE_NOMEM;
    s->db=d;s->id=++d->seq;
    size_t len=0;
    while((n<0 || len<(size_t)n) && sql[len])len++;
    int rc=invoke(d,s,(Frame){.action=1,.n=(I)len},sql);
    if(tail)*tail=sql+(d->frame.used>=0 && (size_t)d->frame.used<=len?d->frame.used:0);
    if(rc || !d->frame.handle){drop(s);return rc;}
    s->readonly=(int)d->frame.readonly;s->explain=(int)d->frame.kind;
    if(d->frame.params && (!reserve(&s->params,&s->np,(size_t)d->frame.params) ||
                          !(s->life=calloc(s->np,sizeof(Param))))){
        simple(s,4);drop(s);return SQLITE_NOMEM;
    }
    /* A single buffer holds integer descriptors and short transient
       text for the reusable, parameter-only insert shape. */
    if(d->frame.arg==1 && s->np>0 && s->np<=64){
        s->bindings=calloc(s->np,2*sizeof(I)+64);
        if(s->bindings)s->texts=(unsigned char *)(s->bindings+2*s->np);
    }
    s->scalar_aggregate=d->frame.arg==2 && !s->np && s->nc==1;
    if(d->frame.slot>0 && (size_t)d->frame.slot<=s->np)s->key_slot=(size_t)d->frame.slot;
    s->next=d->first;d->first=s;*out=s;
    return SQLITE_OK;
}
int sqlite3_prepare_v2(sqlite3 *d,const char *sql,int n,sqlite3_stmt **out,const char **tail){
    return sqlite3_prepare_v3(d,sql,n,0,out,tail);
}
/* The Blood compiler emitted a database-independent mapping. Only execute
 * it here if all referenced slots are still owned by this side. Never cache
 * a row across reset. The ordinary driver still receives binds on expansion. */
static int project(sqlite3_stmt *s){
    for(size_t i=0;i<s->nc;i++){
        Projection *r=s->projection+i;
        if(r->slot>=s->np)return 0;
        Param *p=s->life+r->slot;
        DirectValue v;
        if(!bl_project(p->kind,p->integer,&v))return 0;
        r->cell=(Cell){.kind=v.kind,.integer=v.integer,.number=v.number};
    }
    return 1;
}
int sqlite3_step(sqlite3_stmt *s){
    if(!s)return SQLITE_MISUSE;
    if(s->local && s->row){
        if(s->wide_cells)clear_wide_cells(s);
        if(s->local==2)clear_cells(s);
        s->row=0;
        return s->db->visible=SQLITE_DONE;
    }
    if(s->bindings && !s->db->frame.extended && (s->local || !s->stepped) &&
       bl_append(s->db->owner,s->id,s->bindings,s->np*2,s->texts,s->np*64,&s->db->frame)){
        s->local=4;s->stepped=1;s->row=0;
        return s->db->visible=SQLITE_DONE;
    }
    if(s->scalar_aggregate && !s->db->frame.extended && (s->local || !s->stepped)){
        DirectValue v;
        if(bl_key(s->db->owner,s->id,0,&v)){
            s->integer_key.cell=(Cell){.kind=v.kind,.integer=v.integer,.number=v.number};
            s->local=3;s->stepped=1;s->row=1;
            return s->db->visible=SQLITE_ROW;
        }
    }
    if(s->key_slot && !s->db->frame.extended && (s->local || !s->stepped)){
        const Param *p=s->life+s->key_slot-1;
        DirectValue v;
        if(p->kind==SQLITE_INTEGER && bl_key(s->db->owner,s->id,p->integer,&v)){
            s->local=3;s->stepped=1;s->row=v.kind==SQLITE_INTEGER;
            s->integer_key.cell=(Cell){.kind=v.kind,.integer=v.integer,.number=v.number};
            return s->db->visible=s->row?SQLITE_ROW:SQLITE_DONE;
        }
    }
    if(s->projection && !s->db->frame.extended && (s->local || !s->stepped) && project(s)){
        s->local=1;s->stepped=1;s->row=1;
        return s->db->visible=SQLITE_ROW;
    }
    s->local=0;
    clear_cells(s);
    int rc=simple(s,2);
    if(s->db->frame.kind==2 && rc==SQLITE_ROW){
        const Frame *f=&s->db->frame;
        s->integer_key.cell=(Cell){.kind=f->slot,.integer=f->arg,.number=f->number};
        s->local=3;s->db->visible=rc;
    }else if(s->db->frame.kind==1 && (rc==SQLITE_ROW || rc==SQLITE_DONE)){
        s->local=2;s->db->visible=rc;
    }
    s->stepped=1;s->row=rc==SQLITE_ROW;
    return rc;
}
int sqlite3_reset(sqlite3_stmt *s){
    if(!s)return 0;
    if(s->local){
        if(s->wide_cells)clear_wide_cells(s);
        if(s->local==2)clear_cells(s);
        s->local=s->row=s->db->visible=0;
        if(!s->db->frame.extended){s->stepped=0;return SQLITE_OK;}
    }
    clear_cells(s);
    int rc=simple(s,3);
    s->stepped=0;
    return rc;
}
int sqlite3_finalize(sqlite3_stmt *s){
    if(!s)return 0;
    sqlite3 *d=s->db;
    sqlite3_stmt **prev=&d->first;
    while(*prev && *prev!=s)prev=&(*prev)->next;
    if(!*prev)return SQLITE_MISUSE;
    *prev=s->next;
    int rc=simple(s,4);
    int close=d->zombie && !d->first;
    drop(s);
    if(close)sqlite3_close(d);
    return rc;
}
int sqlite3_stmt_busy(sqlite3_stmt *s){return s && s->row;}
int sqlite3_stmt_readonly(sqlite3_stmt *s){return !s || s->readonly;}
sqlite3_stmt *sqlite3_next_stmt(sqlite3 *d,sqlite3_stmt *s){return s?s->next:d->first;}
sqlite3 *sqlite3_db_handle(sqlite3_stmt *s){return s?s->db:NULL;}
const char *sqlite3_sql(sqlite3_stmt *s){return s?s->sql:NULL;}
char *sqlite3_expanded_sql(sqlite3_stmt *s){
    if(simple(s,7))return NULL;
    char *result=s->db->output;s->db->output=NULL;return result;
}
int sqlite3_bind_parameter_count(sqlite3_stmt *s){return (int)s->np;}
const char *sqlite3_bind_parameter_name(sqlite3_stmt *s,int i){
    return i>0 && (size_t)i<=s->np?s->params[i-1]:NULL;
}
int sqlite3_bind_parameter_index(sqlite3_stmt *s,const char *name){
    for(size_t i=0;i<s->np;i++)if(s->params[i] && !strcmp(name,s->params[i]))return (int)i+1;
    return 0;
}
static int binding(sqlite3_stmt *s,int i,I kind,I arg,double number,const void *ptr,int len,sqlite3_destructor_type destroy){
    Param p={.owner=(void*)ptr,.destroy=destroy};
    if(s && s->local){release_param(&p);return simple(s,14);}
    if(s && !s->stepped && !s->db->frame.extended && i>0 && (size_t)i<=s->np &&
       (kind==SQLITE_INTEGER || kind==SQLITE_FLOAT || kind==SQLITE_NULL ||
        (kind==SQLITE_TEXT && destroy==SQLITE_TRANSIENT && len>=0 && len<=1000000000))){
        size_t idx=(size_t)i-1;
        Param queued={.kind=kind,.integer=arg,.number=number};
        if(kind==SQLITE_TEXT && s->bindings && len<=64){
            queued.owner=s->texts+64*idx;
            queued.integer=len;
            if(len)memmove(queued.owner,ptr,(size_t)len);
        }else if(kind==SQLITE_TEXT){
            queued.owner=copybuf(ptr,(size_t)len);
            if(!queued.owner)return SQLITE_NOMEM;
            queued.integer=len;queued.destroy=free;
        }
        if(s->life[idx].destroy)release_param(s->life+idx);
        s->life[idx]=queued;
        if(s->bindings){
            s->bindings[2*idx]=kind;
            s->bindings[2*idx+1]=queued.integer;
        }
        if(!s->limit || idx<s->dirty)s->dirty=idx;
        if(idx>=s->limit)s->limit=idx+1;
        return SQLITE_OK;
    }
    int rc=s?invoke(s->db,s,(Frame){.action=5,.slot=i,.kind=kind,.arg=arg,.number=number,.n=len},ptr):SQLITE_MISUSE;
    if(rc)release_param(&p);
    else {
        release_param(s->life+i-1);
        s->life[i-1]=p;
        if(s->bindings)s->bindings[2*((size_t)i-1)]=0;
    }
    return rc;
}
int sqlite3_bind_null(sqlite3_stmt *s,int i){return binding(s,i,5,0,0,NULL,0,NULL);}
int sqlite3_bind_int64(sqlite3_stmt *s,int i,sqlite3_int64 x){
    if(s && s->bindings && !s->stepped && !s->db->frame.extended && i>0 && (size_t)i<=s->np){
        size_t k=(size_t)i-1;
        if(s->life[k].destroy)release_param(s->life+k);
        s->life[k].kind=SQLITE_INTEGER;
        s->bindings[2*k]=SQLITE_INTEGER;
        s->bindings[2*k+1]=x;
        /* Use the compact integer pair as the single source of truth
           for both direct appends and fallback binding. bl_next_bind
           checks each queued kind before forwarding a sparse binding. */
        s->dirty=0;s->limit=s->np;
        return SQLITE_OK;
    }
    return binding(s,i,1,x,0,NULL,0,NULL);
}
int sqlite3_bind_int(sqlite3_stmt *s,int i,int x){return sqlite3_bind_int64(s,i,x);}
int sqlite3_bind_double(sqlite3_stmt *s,int i,double x){return binding(s,i,2,0,x,NULL,0,NULL);}
int sqlite3_bind_text(sqlite3_stmt *s,int i,const char *p,int n,sqlite3_destructor_type destroy){
    if(!p)return sqlite3_bind_null(s,i);
    if(n<0)n=(int)strlen(p);
    /* Prepared INSERTs already have stable inline storage. Preserve the
       queued parameter as well, for expanded SQL and non-append fallback. */
    if(s && s->bindings && destroy==SQLITE_TRANSIENT && (unsigned)n<=64u &&
       !s->stepped && !s->db->frame.extended && i>0 && (size_t)i<=s->np){
        size_t k=(size_t)i-1;
        unsigned char *dst=s->texts+64*k;
        if(n)memmove(dst,p,(size_t)n);
        Param *q=s->life+k;
        if(q->destroy)release_param(q);
        q->owner=dst;q->kind=SQLITE_TEXT;q->integer=n;
        s->bindings[2*k]=SQLITE_TEXT;
        s->bindings[2*k+1]=n;
        s->dirty=0;s->limit=s->np;
        return SQLITE_OK;
    }
    return binding(s,i,3,0,0,p,n,destroy);
}
int sqlite3_bind_blob(sqlite3_stmt *s,int i,const void *p,int n,sqlite3_destructor_type destroy){
    return p?binding(s,i,4,0,0,p,n,destroy):sqlite3_bind_null(s,i);
}
int sqlite3_bind_zeroblob(sqlite3_stmt *s,int i,int n){
    if(n>1000000000)return SQLITE_TOOBIG;
    if(n<0)n=0;
    void *p=calloc(n?n:1,1);
    if(!p)return SQLITE_NOMEM;
    int rc=binding(s,i,8,n,0,p,n,SQLITE_TRANSIENT);
    free(p);return rc;
}
int sqlite3_clear_bindings(sqlite3_stmt *s){
    int rc=simple(s,6);
    if(!rc){
        s->dirty=s->limit=0;
        if(s->bindings)memset(s->bindings,0,s->np*2*sizeof(I));
        for(size_t i=0;i<s->np;i++)release_param(s->life+i);
    }
    return rc;
}
int sqlite3_column_count(sqlite3_stmt *s){return s?(int)s->nc:0;}
int sqlite3_data_count(sqlite3_stmt *s){return s && s->row?(int)s->nc:0;}
const char *sqlite3_column_name(sqlite3_stmt *s,int i){return (size_t)i<s->nc?s->names[i]:NULL;}
const char *sqlite3_column_decltype(sqlite3_stmt *s,int i){return (size_t)i<s->nc?s->types[i]:NULL;}
static const Cell missing={.kind=SQLITE_NULL};
static const Cell *cell(sqlite3_stmt *s,int i){return s && s->row && (size_t)i<s->nc?(s->local==1?&s->projection[i].cell:s->local==3?&s->integer_key.cell:s->cells+i):&missing;}
int sqlite3_column_type(sqlite3_stmt *s,int i){return (int)cell(s,i)->kind;}
int sqlite3_column_int(sqlite3_stmt *s,int i){return (int)cell(s,i)->integer;}
sqlite3_int64 sqlite3_column_int64(sqlite3_stmt *s,int i){return cell(s,i)->integer;}
double sqlite3_column_double(sqlite3_stmt *s,int i){return cell(s,i)->number;}
static const Cell *bytes_cell(sqlite3_stmt *s,int i){
    const Cell *c=cell(s,i);
    if(c->kind==SQLITE_INTEGER && (s->local==1 || s->local==3) && !c->data){
        Projection *p=s->local==3?&s->integer_key:s->projection+i;
        I n=bl_integer_text(c->integer,p->text,sizeof p->text);
        if(n<0)return &missing;
        p->cell.data=p->text;p->cell.len=n;
    }
    return c;
}
const unsigned char *sqlite3_column_text(sqlite3_stmt *s,int i){return bytes_cell(s,i)->data;}
const void *sqlite3_column_blob(sqlite3_stmt *s,int i){const Cell *c=bytes_cell(s,i);return c->len?c->data:NULL;}
int sqlite3_column_bytes(sqlite3_stmt *s,int i){return (int)bytes_cell(s,i)->len;}
const char *sqlite3_errmsg(sqlite3 *d){return !d?"out of memory":d->zombie?"bad parameter or other API misuse":d->visible && d->frame.extended && d->message?d->message:d->visible==SQLITE_ROW?"another row available":d->visible==SQLITE_DONE?"no more rows available":d->message?d->message:"not an error";}
int sqlite3_extended_errcode(sqlite3 *d){return d?(d->zombie?SQLITE_MISUSE:d->visible?d->visible:(int)d->frame.extended):SQLITE_NOMEM;}
int sqlite3_errcode(sqlite3 *d){int x=sqlite3_extended_errcode(d);return d && d->extended?x:x&255;}
int sqlite3_error_offset(sqlite3 *d){return d && (!d->visible || d->frame.extended)?(int)d->frame.offset:-1;}
int sqlite3_extended_result_codes(sqlite3 *d,int enabled){
    d->extended=enabled;return invoke(d,NULL,(Frame){.action=10,.arg=enabled},NULL);
}
int sqlite3_get_autocommit(sqlite3 *d){return (int)d->frame.autocommit;}
sqlite3_int64 sqlite3_changes64(sqlite3 *d){return d->frame.changes;}
sqlite3_int64 sqlite3_total_changes64(sqlite3 *d){return d->frame.total;}
int sqlite3_changes(sqlite3 *d){return (int)d->frame.changes;}
int sqlite3_total_changes(sqlite3 *d){return (int)d->frame.total;}
sqlite3_int64 sqlite3_last_insert_rowid(sqlite3 *d){return d->frame.last;}
void sqlite3_set_last_insert_rowid(sqlite3 *d,sqlite3_int64 x){invoke(d,NULL,(Frame){.action=9,.arg=x},NULL);}
unsigned char *sqlite3_serialize(sqlite3 *d,const char *schema,sqlite3_int64 *size,unsigned flags){
    if(size)*size=-1;
    if(invoke(d,NULL,(Frame){.action=8,.n=schema?(I)strlen(schema):0},schema))return NULL;
    if(size)*size=d->frame.used;
    unsigned char *result=d->output;d->output=NULL;
    if(flags&SQLITE_SERIALIZE_NOCOPY){free(result);return NULL;}
    return result;
}
void sqlite3_free(void *p){free(p);}
int sqlite3_exec(sqlite3 *d,const char *sql,sqlite3_callback callback,void *arg,char **error){
    if(error)*error=NULL;
    int rc=0;
    if(d && !d->zombie && sql && *sql && !callback){
        size_t n=strlen(sql);
        /* Longer literal INSERT lists can use the same checked Blood
           parser. Limit speculative scans of arbitrary multi-statement
           scripts. All rejected inputs resume at the original byte. */
        if(n<=128 || (n<=1024*1024 && (sql[0]=='i' || sql[0]=='I'))){
            rc=invoke(d,NULL,(Frame){.action=15,.n=(I)n},sql);
            if(rc || d->frame.used){
                if(rc && error){const char *msg=sqlite3_errmsg(d);*error=copybuf(msg,strlen(msg));}
                return rc;
            }
        }
    }
    while(sql && *sql){
        sqlite3_stmt *s=NULL;
        rc=sqlite3_prepare_v2(d,sql,-1,&s,&sql);
        if(rc || !s)break;
        int n=sqlite3_column_count(s);
        char **vals=callback?calloc((size_t)n+1,sizeof(char*)):NULL;
        if(callback && !vals){sqlite3_finalize(s);return SQLITE_NOMEM;}
        int abort=0;
        while((rc=sqlite3_step(s))==SQLITE_ROW && callback){
            if(sqlite3_column_count(s)!=n){abort=1;break;}
            for(int i=0;i<n;i++)vals[i]=(char*)sqlite3_column_text(s,i);
            if(callback(arg,n,vals,s->names)){abort=1;break;}
        }
        free(vals);
        int done=sqlite3_finalize(s);
        if(abort){rc=invoke(d,NULL,(Frame){.action=12},NULL);break;}
        if(rc==SQLITE_ROW || rc==SQLITE_DONE)rc=done;
        if(rc)break;
        /* The next prepare starts after inter-statement space. Keep the
         * very first statement and sqlite3_prepare_v2 tail unmodified. */
        while(*sql==' ' || (*sql>='\t' && *sql<='\r'))++sql;
    }
    if(rc && error){const char *msg=sqlite3_errmsg(d);*error=copybuf(msg,strlen(msg));}
    return rc;
}

extern I bl_complete(const void *,size_t,I);
static size_t wide_len(const void *p){
    const unsigned char *b=p;
    size_t i=0;
    while(b[i] || b[i+1])i+=2;
    return i;
}
int sqlite3_complete(const char *s){
    return s?(int)bl_complete(s,strlen(s),1):0;
}
int sqlite3_complete16(const void *s){
    return s?(int)bl_complete(s,wide_len(s),2):0;
}
int sqlite3_stmt_isexplain(sqlite3_stmt *s){return s?s->explain:0;}
int sqlite3_bind_zeroblob64(sqlite3_stmt *s,int i,sqlite3_uint64 n){
    if(n>1000000000)return SQLITE_TOOBIG;
    return sqlite3_bind_zeroblob(s,i,(int)n);
}
static int widebind(sqlite3_stmt *s,int i,I kind,const void *p,sqlite3_uint64 n,sqlite3_destructor_type destroy){
    if(!p)return sqlite3_bind_null(s,i);
    if(n>1000000000){
        if(destroy && destroy!=SQLITE_TRANSIENT)destroy((void *)p);
        return SQLITE_TOOBIG;
    }
    return binding(s,i,kind,0,0,p,(int)n,destroy);
}
int sqlite3_bind_blob64(sqlite3_stmt *s,int i,const void *p,sqlite3_uint64 n,sqlite3_destructor_type destroy){
    return widebind(s,i,4,p,n,destroy);
}
int sqlite3_bind_text64(sqlite3_stmt *s,int i,const char *p,sqlite3_uint64 n,sqlite3_destructor_type destroy,unsigned char enc){
    return widebind(s,i,enc==SQLITE_UTF8?3:enc==SQLITE_UTF16BE?7:6,p,n,destroy);
}
int sqlite3_bind_text16(sqlite3_stmt *s,int i,const void *p,int n,sqlite3_destructor_type destroy){
    return widebind(s,i,6,p,(p && n<0)?wide_len(p):(size_t)n,destroy);
}

/* UTF-16 uses native little endian on the platforms built here. The Blood
 * codec understands byte order marks in input. Keep separate storage for
 * statement names, declarations, each current value and connection errors. */
extern I bl_transcode(const void *,size_t,void *,size_t,I);
static unsigned char *converted(const void *src,size_t bytes,int from,size_t *written){
    if(!src || bytes>(SIZE_MAX-2)/2)return NULL;
    size_t cap=bytes*2+2;
    unsigned char *text=malloc(cap);
    if(!text)return NULL;
    I n=bl_transcode(src,bytes,text,cap-2,from);
    if(n<0 || (size_t)n>cap-2){free(text);return NULL;}
    text[n]=0;text[n+1]=0;
    if(written)*written=(size_t)n;
    return text;
}
static const void *wide_meta(sqlite3_stmt *s,int i,int decl){
    if(!s || (size_t)i>=s->nc)return NULL;
    const char *value=decl?s->types[i]:s->names[i];
    if(!value)return NULL;
    void ***list=decl?&s->wide_types:&s->wide_names;
    if(!*list)*list=calloc(s->nc,sizeof(void*));
    if(!*list)return NULL;
    if(!(*list)[i])(*list)[i]=converted(value,strlen(value),SQLITE_UTF8,NULL);
    return (*list)[i];
}
const void *sqlite3_column_name16(sqlite3_stmt *s,int i){return wide_meta(s,i,0);}
const void *sqlite3_column_decltype16(sqlite3_stmt *s,int i){return wide_meta(s,i,1);}
const void *sqlite3_errmsg16(sqlite3 *d){
    static const uint16_t oom[]={111,117,116,32,111,102,32,109,101,109,111,114,121,0};
    if(!d)return oom;
    const char *msg=sqlite3_errmsg(d);
    free(d->wide_error);
    d->wide_error=converted(msg,strlen(msg),SQLITE_UTF8,NULL);
    return d->wide_error?d->wide_error:oom;
}
const void *sqlite3_column_text16(sqlite3_stmt *s,int i){
    const Cell *value=bytes_cell(s,i);
    if(value->kind==SQLITE_NULL || !value->data)return NULL;
    if(!s->wide_sizes)s->wide_sizes=calloc(s->nc,sizeof(size_t));
    if(!s->wide_cells)s->wide_cells=calloc(s->nc,sizeof(void*));
    if(!s->wide_cells || !s->wide_sizes){clear_wide_cells(s);return NULL;}
    if(!s->wide_cells[i]){
        if(value->blob_native){
            size_t n=(size_t)value->len;
            unsigned char *copy=calloc(n+2,1);
            if(!copy)return NULL;
            memcpy(copy,value->data,n);s->wide_cells[i]=copy;s->wide_sizes[i]=n;
        }else s->wide_cells[i]=converted(value->data,(size_t)value->len,SQLITE_UTF8,&s->wide_sizes[i]);
    }
    return s->wide_cells[i];
}
int sqlite3_column_bytes16(sqlite3_stmt *s,int i){
    const Cell *value=cell(s,i);
    if(value->kind==SQLITE_BLOB && !(s->wide_cells && s->wide_cells[i]))return (int)value->len;
    if(!sqlite3_column_text16(s,i))return 0;
    return (int)s->wide_sizes[i];
}
int sqlite3_open16(const void *path,sqlite3 **out){
    if(!out)return SQLITE_MISUSE;
    *out=NULL;
    unsigned char *name=path?converted(path,wide_len(path),SQLITE_UTF16,NULL):NULL;
    if(path && !name)return SQLITE_NOMEM;
    int rc=sqlite3_open((const char*)name,out);
    free(name);
    if(rc==SQLITE_OK)rc=sqlite3_exec(*out,"PRAGMA encoding='UTF-16le'",NULL,NULL,NULL);
    return rc;
}
int sqlite3_prepare16_v3(sqlite3 *d,const void *sql,int bytes,unsigned flags,sqlite3_stmt **out,const void **tail){
    if(tail)*tail=sql;
    if(!out)return SQLITE_MISUSE;
    *out=NULL;
    if(!sql || !d)return SQLITE_MISUSE;
    size_t len=bytes<0?wide_len(sql):(size_t)bytes&~(size_t)1;
    if(len>1000000000)return SQLITE_TOOBIG;
    size_t n=0;
    unsigned char *utf8=converted(sql,len,SQLITE_UTF16,&n);
    if(!utf8)return SQLITE_NOMEM;
    const char *end=NULL;
    int rc=sqlite3_prepare_v3(d,(const char*)utf8,(int)n,flags,out,&end);
    if(tail && end && end>=(const char*)utf8){
        size_t used=0;
        unsigned char *prefix=converted(utf8,(size_t)(end-(const char*)utf8),SQLITE_UTF8,&used);
        if(!prefix){
            sqlite3_finalize(*out);*out=NULL;free(utf8);return SQLITE_NOMEM;
        }
        free(prefix);
        const unsigned char *b=sql;
        /* SQLite counts the decoded prefix without the input byte-order mark. */
        *tail=b+(used<len?used:len);
    }
    free(utf8);
    return rc;
}
int sqlite3_prepare16_v2(sqlite3 *d,const void *sql,int n,sqlite3_stmt **out,const void **tail){
    return sqlite3_prepare16_v3(d,sql,n,0,out,tail);
}
