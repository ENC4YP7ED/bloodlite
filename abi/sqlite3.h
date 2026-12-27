/* BloodLite's experimental C interface. This is a standalone header.
 * Includes only supported entry points. One caller at a time per connection.
 * Only private memory databases are supported in this adapter. */
#ifndef BLOODLITE_COMPAT_H
#define BLOODLITE_COMPAT_H
#ifdef __cplusplus
extern "C" {
#endif
typedef struct sqlite3 sqlite3;
typedef struct sqlite3_stmt sqlite3_stmt;
typedef long long sqlite3_int64;
typedef unsigned long long sqlite3_uint64;
typedef void (*sqlite3_destructor_type)(void *);
typedef int (*sqlite3_callback)(void *,int,char **,char **);
#define SQLITE_STATIC ((sqlite3_destructor_type)0)
#define SQLITE_TRANSIENT ((sqlite3_destructor_type)-1)
#define SQLITE_UTF8 1
#define SQLITE_UTF16LE 2
#define SQLITE_UTF16BE 3
#define SQLITE_UTF16 4
#define SQLITE_OK 0
#define SQLITE_ERROR 1
#define SQLITE_ABORT 4
#define SQLITE_BUSY 5
#define SQLITE_NOMEM 7
#define SQLITE_READONLY 8
#define SQLITE_CANTOPEN 14
#define SQLITE_TOOBIG 18
#define SQLITE_CONSTRAINT 19
#define SQLITE_MISMATCH 20
#define SQLITE_MISUSE 21
#define SQLITE_RANGE 25
#define SQLITE_NOTADB 26
#define SQLITE_ROW 100
#define SQLITE_DONE 101
#define SQLITE_INTEGER 1
#define SQLITE_FLOAT 2
#define SQLITE_TEXT 3
#define SQLITE_BLOB 4
#define SQLITE_NULL 5
#define SQLITE_CONSTRAINT_CHECK 275
#define SQLITE_CONSTRAINT_FOREIGNKEY 787
#define SQLITE_CONSTRAINT_NOTNULL 1299
#define SQLITE_CONSTRAINT_PRIMARYKEY 1555
#define SQLITE_CONSTRAINT_TRIGGER 1811
#define SQLITE_CONSTRAINT_UNIQUE 2067
#define SQLITE_CONSTRAINT_ROWID 2579
#define SQLITE_CONSTRAINT_DATATYPE 3091
#define SQLITE_OPEN_READWRITE 2
#define SQLITE_OPEN_CREATE 4
#define SQLITE_OPEN_MEMORY 128
#define SQLITE_PREPARE_PERSISTENT 1
#define SQLITE_SERIALIZE_NOCOPY 1
int sqlite3_open(const char *, sqlite3 **);
int sqlite3_open_v2(const char *,sqlite3 **,int,const char *);
int sqlite3_close(sqlite3 *);
int sqlite3_close_v2(sqlite3 *);
int sqlite3_exec(sqlite3 *,const char *,sqlite3_callback,void *,char **);
int sqlite3_prepare_v2(sqlite3 *,const char *,int,sqlite3_stmt **,const char **);
int sqlite3_prepare_v3(sqlite3 *,const char *,int,unsigned,sqlite3_stmt **,const char **);
int sqlite3_step(sqlite3_stmt *);
int sqlite3_reset(sqlite3_stmt *);
int sqlite3_finalize(sqlite3_stmt *);
int sqlite3_stmt_busy(sqlite3_stmt *);
int sqlite3_stmt_readonly(sqlite3_stmt *);
sqlite3_stmt *sqlite3_next_stmt(sqlite3 *,sqlite3_stmt *);
sqlite3 *sqlite3_db_handle(sqlite3_stmt *);
const char *sqlite3_sql(sqlite3_stmt *);
char *sqlite3_expanded_sql(sqlite3_stmt *);
int sqlite3_bind_parameter_count(sqlite3_stmt *);
int sqlite3_bind_parameter_index(sqlite3_stmt *,const char *);
const char *sqlite3_bind_parameter_name(sqlite3_stmt *,int);
int sqlite3_bind_null(sqlite3_stmt *,int);
int sqlite3_bind_int(sqlite3_stmt *,int,int);
int sqlite3_bind_int64(sqlite3_stmt *,int,sqlite3_int64);
int sqlite3_bind_double(sqlite3_stmt *,int,double);
int sqlite3_bind_text(sqlite3_stmt *,int,const char *,int,sqlite3_destructor_type);
int sqlite3_bind_blob(sqlite3_stmt *,int,const void *,int,sqlite3_destructor_type);
int sqlite3_bind_zeroblob(sqlite3_stmt *,int,int);
int sqlite3_clear_bindings(sqlite3_stmt *);
int sqlite3_column_count(sqlite3_stmt *);
int sqlite3_data_count(sqlite3_stmt *);
const char *sqlite3_column_name(sqlite3_stmt *,int);
const char *sqlite3_column_decltype(sqlite3_stmt *,int);
int sqlite3_column_type(sqlite3_stmt *,int);
int sqlite3_column_int(sqlite3_stmt *,int);
sqlite3_int64 sqlite3_column_int64(sqlite3_stmt *,int);
double sqlite3_column_double(sqlite3_stmt *,int);
const unsigned char *sqlite3_column_text(sqlite3_stmt *,int);
const void *sqlite3_column_blob(sqlite3_stmt *,int);
int sqlite3_column_bytes(sqlite3_stmt *,int);
const char *sqlite3_errmsg(sqlite3 *);
int sqlite3_errcode(sqlite3 *);
int sqlite3_error_offset(sqlite3 *);
int sqlite3_extended_errcode(sqlite3 *);
int sqlite3_extended_result_codes(sqlite3 *,int);
int sqlite3_get_autocommit(sqlite3 *);
int sqlite3_changes(sqlite3 *);
int sqlite3_total_changes(sqlite3 *);
sqlite3_int64 sqlite3_changes64(sqlite3 *);
sqlite3_int64 sqlite3_total_changes64(sqlite3 *);
sqlite3_int64 sqlite3_last_insert_rowid(sqlite3 *);
void sqlite3_set_last_insert_rowid(sqlite3 *,sqlite3_int64);
unsigned char *sqlite3_serialize(sqlite3 *,const char *,sqlite3_int64 *,unsigned);
int sqlite3_open16(const void *,sqlite3 **);
int sqlite3_prepare16_v2(sqlite3 *,const void *,int,sqlite3_stmt **,const void **);
int sqlite3_prepare16_v3(sqlite3 *,const void *,int,unsigned,sqlite3_stmt **,const void **);
const void *sqlite3_column_name16(sqlite3_stmt *,int);
const void *sqlite3_column_decltype16(sqlite3_stmt *,int);
const void *sqlite3_column_text16(sqlite3_stmt *,int);
int sqlite3_column_bytes16(sqlite3_stmt *,int);
const void *sqlite3_errmsg16(sqlite3 *);
int sqlite3_complete(const char *);
int sqlite3_complete16(const void *);
int sqlite3_stmt_isexplain(sqlite3_stmt *);
int sqlite3_bind_text16(sqlite3_stmt *,int,const void *,int,sqlite3_destructor_type);
int sqlite3_bind_text64(sqlite3_stmt *,int,const char *,sqlite3_uint64,sqlite3_destructor_type,unsigned char);
int sqlite3_bind_blob64(sqlite3_stmt *,int,const void *,sqlite3_uint64,sqlite3_destructor_type);
int sqlite3_bind_zeroblob64(sqlite3_stmt *,int,sqlite3_uint64);
void sqlite3_free(void *);
#ifdef __cplusplus
}
#endif
#endif
