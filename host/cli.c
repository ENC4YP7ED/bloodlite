/* BloodLite command-line host. SQL and database formats belong to Blood. */
#ifdef _WIN32
# define WIN32_LEAN_AND_MEAN
# define _CRT_SECURE_NO_WARNINGS
# include <windows.h>
# include <io.h>
# include <wchar.h>
#else
# define _POSIX_C_SOURCE 200809L
# define _XOPEN_SOURCE 700
# ifdef __APPLE__
#  define _DARWIN_C_SOURCE
# endif
# include <sys/stat.h>
# include <unistd.h>
#endif
#include <errno.h>
#include <time.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bloodlite.h"

#define LIMIT (64u * 1024u * 1024u)
#define OUT_CAP 32768u
#define ERR_CAP 8192u
#define DB_CAP 32768u
#define WINDOW_CAP (8192u + 4u * 4096u)
#if WINDOW_CAP > DB_CAP
# error "The point lookup window must fit in the initial image buffer"
#endif
#if defined(_WIN32) && defined(BLOODLITE_WINDOWS_TEXT)
# define MOUNT_PROTOCOL 6
# define PROFILE_NAME " (Windows text)"
#else
# define MOUNT_PROTOCOL 4
# define PROFILE_NAME ""
#endif
#ifdef _WIN32
typedef wchar_t Ch;
typedef HANDLE File;
typedef BY_HANDLE_FILE_INFORMATION Meta;
# define S(x) L##x
# define LEN wcslen
# define CMP wcscmp
# define INVALID INVALID_HANDLE_VALUE
# define close_file CloseHandle
#else
typedef char Ch;
typedef int File;
typedef struct stat Meta;
# define S(x) x
# define LEN strlen
# define CMP strcmp
# define INVALID (-1)
# define close_file close
#endif

typedef struct {
    const Ch *path;
    File handle;
    Meta original;
    uint8_t *bytes;
    size_t size;
} DatabaseFile;

static Ch *suffix(const Ch *path, const Ch *end) {
    size_t n = LEN(path), m = LEN(end) + 1;
    if (n > SIZE_MAX / sizeof(Ch) - m) return NULL;
    Ch *s = malloc(sizeof(Ch) * (n + m));
    if (s) {
        memcpy(s, path, n * sizeof(Ch));
        memcpy(s + n, end, m * sizeof(Ch));
    }
    return s;
}

static int absent(const Ch *path) {
#ifdef _WIN32
    return GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES &&
           GetLastError() == ERROR_FILE_NOT_FOUND;
#else
    struct stat st;
    return lstat(path, &st) < 0 && errno == ENOENT;
#endif
}

/* The offline engine never tries to recover or merge journal files. */
static int no_sidecars(const Ch *path) {
    const Ch *ends[] = {S("-wal"), S("-shm"), S("-journal")};
    for (size_t i = 0; i < sizeof ends / sizeof *ends; ++i) {
        Ch *p = suffix(path, ends[i]);
        int ok = p && absent(p);
        free(p);
        if (!ok) return 0;
    }
    return 1;
}

static int transfer(File f, uint8_t *p, size_t n, int writing) {
    while (n) {
#ifdef _WIN32
        DWORD used;
        BOOL ok = writing ? WriteFile(f, p, (DWORD)n, &used, NULL)
                          : ReadFile(f, p, (DWORD)n, &used, NULL);
        if (!ok || !used) return 0;
#else
        ssize_t used = writing ? write(f, p, n) : read(f, p, n);
        if (used < 0 && errno == EINTR) continue;
        if (used <= 0) return 0;
#endif
        p += used;
        n -= (size_t)used;
    }
    return 1;
}

#ifdef _WIN32
static int file_meta(File f, Meta *m) {
    return GetFileType(f) == FILE_TYPE_DISK &&
           GetFileInformationByHandle(f, m) && m->nNumberOfLinks == 1 &&
           !(m->dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT));
}

static int same_file(const DatabaseFile *db) {
    const Meta *a = &db->original;
    File file = CreateFileW(db->path, FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
        OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (file == INVALID) return 0;
    Meta b;
    int match = file_meta(file, &b) &&
        a->dwVolumeSerialNumber == b.dwVolumeSerialNumber &&
        a->nFileIndexHigh == b.nFileIndexHigh && a->nFileIndexLow == b.nFileIndexLow &&
        a->dwFileAttributes == b.dwFileAttributes &&
        a->nFileSizeHigh == b.nFileSizeHigh && a->nFileSizeLow == b.nFileSizeLow &&
        CompareFileTime(&a->ftLastWriteTime, &b.ftLastWriteTime) == 0;
    CloseHandle(file);
    return match;
}
#else
static int same_file(const DatabaseFile *db) {
    const Meta *a = &db->original;
    Meta b;
# ifdef __APPLE__
#  define MTIME st_mtimespec
#  define CTIME st_ctimespec
# else
#  define MTIME st_mtim
#  define CTIME st_ctim
# endif
    return lstat(db->path, &b) == 0 && a->st_dev == b.st_dev &&
           a->st_ino == b.st_ino && a->st_size == b.st_size && b.st_nlink == 1 &&
           a->MTIME.tv_sec == b.MTIME.tv_sec && a->MTIME.tv_nsec == b.MTIME.tv_nsec &&
           a->CTIME.tv_sec == b.CTIME.tv_sec && a->CTIME.tv_nsec == b.CTIME.tv_nsec;
}
#endif

static const char *open_snapshot(DatabaseFile *db, int readonly) {
    const char *unsafe = "expected an accessible regular file with no other links up to 64 MiB";
    if (!db->path) return NULL;
    if (!no_sidecars(db->path)) return "refusing to open a database with sidecars or an inaccessible path";
    if (absent(db->path)) return readonly ? "read-only database does not exist" : NULL;
    Meta *m = &db->original;
#ifdef _WIN32
    db->handle = CreateFileW(db->path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                             NULL, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (db->handle == INVALID || !file_meta(db->handle, m) ||
        m->nFileSizeHigh || m->nFileSizeLow > LIMIT) return unsafe;
    db->size = (size_t)m->nFileSizeLow;
#else
    int flags = readonly ? O_RDONLY : O_RDWR;
    db->handle = open(db->path, flags | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (db->handle == INVALID || fstat(db->handle, m) || !S_ISREG(m->st_mode) ||
        m->st_nlink != 1 || m->st_size < 0 || m->st_size > LIMIT) return unsafe;
    struct flock lock = {0};
    lock.l_type = readonly ? F_RDLCK : F_WRLCK;
    lock.l_whence = SEEK_SET;
    if (fcntl(db->handle, F_SETLK, &lock) < 0) return "database is busy";
    db->size = (size_t)m->st_size;
#endif
    return NULL;
}

static const char *read_snapshot(DatabaseFile *db) {
    if (db->handle == INVALID) return NULL;
    db->bytes = malloc(db->size + 1);
    if (!db->bytes || !transfer(db->handle, db->bytes, db->size, 0) ||
        !same_file(db) || !no_sidecars(db->path)) return "database changed or could not be read";
    return NULL;
}

static const char *load(DatabaseFile *db, int readonly) {
    const char *error = open_snapshot(db, readonly);
    return error ? error : read_snapshot(db);
}

/* A declined probe publishes nothing. On Windows the caller restores
   the shared handle's position before falling back to a full snapshot.
   The Blood planner requests physical ranges and only sees initialized
   bytes. It has no path to the general, potentially mutating interpreter. */
typedef struct { int64_t offset, size; } PointWindow;
extern int64_t bl_point_window(const uint8_t *,size_t,const uint8_t *,size_t,int64_t,
                               const int64_t *,size_t,uint8_t *,size_t,PointWindow *);
extern int64_t bl_point_window_eol(const uint8_t *,size_t,const uint8_t *,size_t,int64_t,
                                   const int64_t *,size_t,uint8_t *,size_t,PointWindow *,
                                   const uint8_t *,size_t);
static int read_window(DatabaseFile *db,const uint8_t *sql,size_t sql_n,
                       uint8_t *packed,uint8_t *result,int64_t *result_n,
                       const uint8_t *eol,size_t eol_n) {
    int64_t offsets[4];
    size_t used=0, count=0;
    PointWindow request={0,8192};
    for (;;) {
        if (request.offset<0 || request.size<=0 || (uint64_t)request.offset>db->size ||
            (uint64_t)request.size>db->size-(size_t)request.offset ||
            (uint64_t)request.size>WINDOW_CAP-used) return 0;
        size_t remain=(size_t)request.size;
#ifdef _WIN32
        LARGE_INTEGER at;
        at.QuadPart=request.offset;
        if (!SetFilePointerEx(db->handle,at,NULL,FILE_BEGIN) ||
            !transfer(db->handle,packed+used,remain,0)) return 0;
        used+=remain;
#else
        off_t at=(off_t)request.offset;
        while (remain) {
            ssize_t n=pread(db->handle,packed+used,remain,at);
            if (n<0 && errno==EINTR) continue;
            if (n<=0) return 0;
            at+=n; used+=(size_t)n; remain-=(size_t)n;
        }
#endif
        int64_t rc=eol
            ? bl_point_window_eol(sql,sql_n,packed,used,(int64_t)db->size,
                                  offsets,count,result,OUT_CAP,&request,eol,eol_n)
            : bl_point_window(sql,sql_n,packed,used,(int64_t)db->size,
                              offsets,count,result,OUT_CAP,&request);
        if (blood_last_trap_code()) return -1;
        if (rc==2) {
            if (request.size<0 || request.size>OUT_CAP || !same_file(db) ||
                !no_sidecars(db->path)) return -1;
            *result_n=request.size;
            return 1;
        }
        if (rc!=1 || count==4) return 0;
        offsets[count++]=request.offset;
    }
}

/* Recheck identity, bytes and sidecars immediately before atomic replacement.
   Non-cooperating writers must still be closed for the entire invocation. */
static int unchanged(const DatabaseFile *db) {
    if (db->handle == INVALID) return absent(db->path) && no_sidecars(db->path);
    if (!same_file(db)) return 0;
#ifdef _WIN32
    LARGE_INTEGER zero = {0};
    if (!SetFilePointerEx(db->handle, zero, NULL, FILE_BEGIN)) return 0;
#else
    if (lseek(db->handle, 0, SEEK_SET) < 0) return 0;
#endif
    uint8_t block[16384];
    for (size_t offset = 0; offset < db->size; ) {
        size_t n = db->size - offset;
        if (n > sizeof block) n = sizeof block;
        if (!transfer(db->handle, block, n, 0) || memcmp(block, db->bytes + offset, n)) return 0;
        offset += n;
    }
    return no_sidecars(db->path) && same_file(db);
}

#ifdef _WIN32
static int save(const DatabaseFile *db, uint8_t *image, size_t n) {
    if (db->handle != INVALID && (db->original.dwFileAttributes & FILE_ATTRIBUTE_READONLY)) return 0;
    for (unsigned attempt = 0; attempt < 64; ++attempt) {
        Ch tail[64];
        swprintf(tail, 64, L".bloodlite-%lu-%u.tmp", (unsigned long)GetCurrentProcessId(), attempt);
        Ch *temp = suffix(db->path, tail);
        if (!temp) return 0;
        File f = CreateFileW(temp, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
        if (f == INVALID) {
            DWORD error = GetLastError();
            free(temp);
            if (error == ERROR_FILE_EXISTS) continue;
            return 0;
        }
        int ok = transfer(f, image, n, 1) && FlushFileBuffers(f);
        if (!CloseHandle(f)) ok = 0;
        if (ok && unchanged(db)) {
            ok = db->handle == INVALID
                ? MoveFileExW(temp, db->path, MOVEFILE_WRITE_THROUGH)
                : ReplaceFileW(db->path, temp, NULL, 0, NULL, NULL);
        } else ok = 0;
        if (!ok) DeleteFileW(temp);
        free(temp);
        return ok;
    }
    return 0;
}
#else
static void sync_parent(Ch *path) {
    Ch *slash = strrchr(path, '/');
    if (slash) slash[slash == path] = 0;
    int dir = open(slash ? path : ".", O_RDONLY | O_CLOEXEC | O_DIRECTORY);
    if (dir >= 0) {
        if (fsync(dir) != 0 && errno != EINVAL) fputs("bloodlite: directory sync failed after save\n", stderr);
        close(dir);
    }
}

static int save(const DatabaseFile *db, uint8_t *image, size_t n) {
    Ch *temp = suffix(db->path, ".bloodlite-XXXXXX");
    if (!temp) return 0;
    int f = mkstemp(temp);
    if (f < 0) { free(temp); return 0; }
    int ok = transfer(f, image, n, 1);
    if (ok && db->handle != INVALID) {
        const Meta *m = &db->original;
        ok = m->st_uid == geteuid() && fchown(f, (uid_t)-1, m->st_gid) == 0 &&
             fchmod(f, m->st_mode & 0777) == 0;
    }
    ok = ok && fsync(f) == 0;
    if (close(f) != 0) ok = 0;
    ok = ok && unchanged(db);
    if (ok) {
        /* A new file must never replace a file created by someone else. */
        if (db->handle == INVALID) ok = link(temp, db->path) == 0;
        else ok = rename(temp, db->path) == 0;
    }
    if (!ok || db->handle == INVALID) unlink(temp);
    if (ok) sync_parent(temp);
    free(temp);
    return ok;
}
#endif

static uint8_t *read_sql(const Ch *arg, size_t *n) {
    if (arg) {
#ifdef _WIN32
        int size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, arg, -1, NULL, 0, NULL, NULL);
        if (size <= 0 || size - 1 > (int)LIMIT) return NULL;
        uint8_t *p = malloc((size_t)size);
        if (!p || !WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, arg, -1, (char *)p, size, NULL, NULL)) {
            free(p);
            return NULL;
        }
        *n = (size_t)size - 1;
#else
        *n = strlen(arg);
        if (*n > LIMIT) return NULL;
        uint8_t *p = (uint8_t *)strdup(arg);
#endif
        return p;
    }
    size_t cap = 8192;
    uint8_t *p = malloc(cap);
    if (!p) return NULL;
    *n = 0;
    for (;;) {
        *n += fread(p + *n, 1, cap - *n, stdin);
        if (ferror(stdin) || *n > LIMIT) break;
        if (feof(stdin)) return p;
        if (*n == cap) {
            cap = cap >= LIMIT / 2 ? LIMIT + 1 : cap * 2;
            uint8_t *next = realloc(p, cap);
            if (!next) break;
            p = next;
        }
    }
    free(p);
    return NULL;
}

static int collect_input(uint8_t **all, size_t *used, size_t *capacity,
                         int64_t *frames, size_t *count, const Ch *arg, int64_t source) {
    size_t n = 0;
    uint8_t *part = read_sql(arg, &n);
    if (!part || n > 8388608u - *used) { free(part); return 0; }
    /* A sole input owns a valid contiguous buffer already. Record its
       logical capacity conservatively if another argument follows. */
    if (!*all) {
        *all=part;
        *capacity=n;
    } else {
        if (*used + n > *capacity) {
            size_t cap = 4096;
            while (cap < *used+n) cap *= 2;
            uint8_t *p = realloc(*all, cap);
            if (!p) { free(part); return 0; }
            *all=p;
            *capacity=cap;
        }
        memcpy(*all+*used, part, n);
        free(part);
    }
    *used+=n;
    frames[(*count)++] = source;
    frames[(*count)++] = (int64_t)n;
    return 1;
}

static Ch *db_path(const Ch *path) {
    if (!path) return NULL;
#ifdef _WIN32
    return _wfullpath(NULL, path, 0);
#else
    char *resolved = realpath(path, NULL);
    if (resolved) return resolved;
    if (*path == '/') return strdup(path);
    char *cwd = getcwd(NULL,0);
    if (!cwd) return NULL;
    char *dir = suffix(cwd, "/");
    free(cwd);
    if (!dir) return NULL;
    char *name = suffix(dir, path);
    free(dir);
    return name;
#endif
}

/* Closed-file mounts. An invocation may ask for another immutable image.
 * No updates are published until the final call completes. */
typedef struct {
    DatabaseFile file;
    Ch *name, *absolute;
    uint8_t *replacement;
    size_t size;
} MountedFile;
static void store32(uint8_t *p,size_t n) {
    for(int k=3;k>=0;k--){p[k]=(uint8_t)n;n>>=8;}
}
static size_t read32(const uint8_t *p) {
    return ((size_t)p[0]<<24)|((size_t)p[1]<<16)|((size_t)p[2]<<8)|p[3];
}
static Ch *mount_path(const uint8_t *bytes,size_t n) {
    if(!n || n>32767 || memchr(bytes,0,n))return NULL;
#ifdef _WIN32
    int len=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(const char*)bytes,(int)n,NULL,0);
    if(!len)return NULL;
    Ch *p=calloc((size_t)len+1,sizeof(Ch));
    if(p && !MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(const char*)bytes,(int)n,p,len)){
        free(p);return NULL;
    }
    return p;
#else
    Ch *p=malloc(n+1);
    if(p){memcpy(p,bytes,n);p[n]=0;}
    return p;
#endif
}
static int same_path(const Ch *a,const Ch *b){
    if(!a || !b)return 0;
#ifdef _WIN32
    return !_wcsicmp(a,b);
#else
    return !strcmp(a,b);
#endif
}
static const char *add_mount(MountedFile *items,size_t k,const Ch *main_path,
        const uint8_t *name,size_t n,int readonly,uint8_t **raw,size_t *used) {
    MountedFile *m=items+k;
    m->file.handle=INVALID;
    m->name=mount_path(name,n);
    if(!m->name || !(m->absolute=db_path(m->name)))return "invalid attached database path";
    if(same_path(main_path,m->absolute))return "attached path aliases the main file";
    for(size_t j=0;j<k;j++)
        if(same_path(items[j].absolute,m->absolute))return "duplicate attached database path";
    m->file.path=m->name;
    const char *failure=load(&m->file,readonly);
    if(failure)return failure;
    size_t z=0;
    uint8_t *p=read_sql(m->absolute,&z);
    if(!p)return "attached database path conversion failed";
    size_t len=16+n+z+m->file.size;
    if(len>LIMIT-*used){free(p);return "attached images exceed 64 MiB total";}
    uint8_t *all=realloc(*raw,*used+len);
    if(!all){free(p);return "out of memory";}
    *raw=all;
    uint8_t *b=all+*used;
    store32(b,n);store32(b+4,z);store32(b+8,m->file.size);store32(b+12,m->file.handle!=INVALID);
    memcpy(b+16,name,n);
    memcpy(b+16+n,p,z);
    if(m->file.size)memcpy(b+16+n+z,m->file.bytes,m->file.size);
    *used+=len;
    free(p);
    return NULL;
}
static int stage_mounts(MountedFile *items,size_t count,uint8_t *raw,size_t n) {
    while(n){
        if(n<8)return 0;
        size_t k=read32(raw),size=read32(raw+4);
        if(k>=count || size>n-8 || items[k].replacement || !unchanged(&items[k].file))return 0;
        items[k].replacement=raw+8;items[k].size=size;
        raw+=8+size;n-=8+size;
    }
    return 1;
}

static void usage(FILE *stream) {
    fputs("Usage: bloodlite [OPTIONS] [FILE [SQL ...]]\n"
          "Use :memory: or omit FILE for a temporary database.\n"
          "Without SQL, the entire script is read from stdin until EOF.\n"
          "  -list | -csv | -json | -quote | -tabs   Output format\n"
          "  -column | -box | -markdown | -table | -line | -html | -ascii\n"
          "  -header | -noheader                      Column headings\n"
          "  -cmd SQL                                 Run before other inputs\n"
          "  -batch                                   Read a script (default)\n"
          "  -echo                                    Echo input commands\n"
          "  -bail                                    Stop on the first error\n"
          "  -readonly                                Reject writes\n"
          "  --                                       End options\n"
          "Exclusive offline use only. Close other database clients first.\n", stream);
}

static int64_t wall_clock_ms(void) {
#ifdef _WIN32
    FILETIME now;
    ULARGE_INTEGER ticks;
    GetSystemTimeAsFileTime(&now);
    ticks.LowPart = now.dwLowDateTime;
    ticks.HighPart = now.dwHighDateTime;
    return (int64_t)(ticks.QuadPart/10000) - INT64_C(11644473600000);
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) return (int64_t)time(NULL) * 1000;
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
#endif
}

static int valid_n(int64_t n) { return n >= 0 && n <= LIMIT; }

#ifdef _WIN32
int wmain(int argc, Ch **argv) {
#if defined(_MSC_VER)
    /* Defer the OS entropy provider until the first request. The CLI
       imports only system libraries and does not load external modules. */
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)) {
        fputs("bloodlite: could not initialize system DLL search\n",stderr);
        return 2;
    }
#endif
    _setmode(_fileno(stdin), _O_BINARY);
#ifdef BLOODLITE_WINDOWS_TEXT
    _setmode(_fileno(stdout), _O_TEXT);
    _setmode(_fileno(stderr), _O_TEXT);
#else
    _setmode(_fileno(stdout), _O_BINARY);
    _setmode(_fileno(stderr), _O_BINARY);
#endif
#else
int main(int argc, Ch **argv) {
#endif
    bl_status st = {0};
    const Ch *sep = NULL, *nulltext = NULL, *end = NULL;
    /* Each argument contributes at most one frame, plus optional stdin.
       During parsing the second slot holds an argv index (0 for a switch).
       Startup batches and explicit empty endings use ordered settings. Otherwise we use
       the original scalar options and collect just the SQL below. */
    enum { CLI_HEADER_ON=16, CLI_HEADER_OFF, CLI_SEPARATOR, CLI_NULL_TEXT, CLI_LINE_END, CLI_ORDERED, CLI_ECHO };
    int64_t *frames = calloc(((size_t)argc+2)*2, sizeof(*frames));
    if (!frames) return 2;
    size_t staged = 2;  /* Reserve the private ordered-frame marker. */
    int ordered = 0, i = 1;
    for (; i < argc && argv[i][0] == S('-'); ++i) {
        const Ch *option = argv[i] + 1;
        if (!CMP(option, S("-"))) { ++i; break; }
        if (*option == S('-')) ++option;
        int action, value = 0;
#define IS(name) (CMP(option, S(name)) == 0)
        if (IS("batch")) continue;
        else if (IS("cmd") && i+1<argc) {
            ordered = 1;
            ++i;
            frames[staged++] = -i;
            frames[staged++] = i;
            continue;
        }
        else if (IS("header") || IS("headers")) action = CLI_HEADER_ON;
        else if (IS("noheader") || IS("noheaders")) action = CLI_HEADER_OFF;
        else if (IS("column")) action = 5;
        else if (IS("box")) action = 6;
        else if (IS("markdown")) action = 7;
        else if (IS("table")) action = 8;
        else if (IS("line")) action = 9;
        else if (IS("html")) action = 10;
        else if (IS("ascii")) action = 12;
        else if (IS("separator") && i+1<argc) action = CLI_SEPARATOR;
        else if (IS("nullvalue") && i+1<argc) action = CLI_NULL_TEXT;
        else if (IS("newline") && i+1<argc) action = CLI_LINE_END;
        else if (IS("echo")) { action = CLI_ECHO; ordered = 1; }
        else if (IS("bail")) { st.bail = 1; continue; }
        else if (IS("readonly")) { st.readonly = 1; continue; }
        else if (IS("csv")) action = BL_CSV;
        else if (IS("json")) action = BL_JSON;
        else if (IS("list")) action = BL_LIST;
        else if (IS("tabs")) action = BL_TABS;
        else if (IS("quote")) action = BL_QUOTE;
        else if (IS("help") || IS("h") || IS("?")) { free(frames); usage(stdout); return 0; }
        else if (IS("version")) { free(frames); puts("BloodLite 0.6.33 Preview" PROFILE_NAME); return 0; }
        else { free(frames); usage(stderr); return 2; }
#undef IS
        if (action >= CLI_SEPARATOR && action <= CLI_LINE_END) value = ++i;
        /* An explicit empty line ending is distinct from the default LF.
           Ordered frames preserve the switch even with no payload. */
        if (action==CLI_LINE_END && !argv[value][0]) ordered=1;
        frames[staged++] = INT64_MIN + action;
        frames[staged++] = value;
    }
    DatabaseFile db = {0};
    db.handle = INVALID;
    if (i < argc) {
        if (CMP(argv[i], S(":memory:")) != 0) db.path = argv[i];
        ++i;
    }
    size_t sql_n = 0, cap = 0, frame_n = ordered ? 2 : 0;
    size_t option_n = 0, option_cap = 0;
    uint8_t *options = NULL;
    uint8_t *sql = NULL;
    int ok = 1;
    for (size_t j=2; ok && j<staged; j+=2) {
        int64_t src = frames[j], arg = frames[j+1];
        if (!ordered) {
            int action = (int)(src - INT64_MIN);
            if (action == CLI_HEADER_ON) st.headers = 1;
            else if (action == CLI_HEADER_OFF) st.headers = -1;
            else if (action == CLI_SEPARATOR) sep = argv[arg];
            else if (action == CLI_NULL_TEXT) nulltext = argv[arg];
            else if (action == CLI_LINE_END) end = argv[arg];
            else st.mode = action;
        } else if (arg && src<=INT64_MIN+CLI_LINE_END) {
            /* The separator slot carries the concatenated UTF-8 option
               values. They never enter SQL or count against its limit. */
            ok=collect_input(&options, &option_n, &option_cap, frames, &frame_n, argv[arg], src);
        } else if (arg) {
            ok=collect_input(&sql, &sql_n, &cap, frames, &frame_n, argv[arg], src);
        } else {
            /* The switch is already in place and has no payload. */
            frame_n+=2;
        }
    }
    if (ordered) {
        frames[0] = INT64_MIN + CLI_ORDERED;
        frames[1] = (int64_t)option_n;
    }
    if (ok && i==argc) ok=collect_input(&sql, &sql_n, &cap, frames, &frame_n, NULL, 0);
    for (; ok && i<argc; ++i)
        ok=collect_input(&sql, &sql_n, &cap, frames, &frame_n, argv[i], i);
    if (!ok) {
        free(sql); free(frames); free(options);
        fputs("bloodlite: cannot read SQL (8 MiB limit)\n", stderr);
        return 2;
    }
    int readonly = st.readonly != 0;
    bl_mount_info io={MOUNT_PROTOCOL,0};
    MountedFile mounts[10] = {0};
    uint8_t *request=NULL,*writes=NULL;
    size_t count=0,used=0;
    const char *error = open_snapshot(&db, readonly);
    int rc = 2;
    uint8_t *result = NULL, *errors = NULL, *image = NULL;
    if (error) goto done;
    /* The three independent spans share one owner. Larger completed
       replies request the exact lengths once without re-running SQL. */
    size_t out_cap=OUT_CAP,err_cap=ERR_CAP,db_cap=DB_CAP;
    result = malloc(out_cap+err_cap+db_cap);
    if (!result) {error="out of memory";goto done;}
    errors = result+out_cap;
    image = errors+err_cap;
    if (db.size>=65536 && frame_n==2 && frames[0]>=0 && frames[1]==(int64_t)sql_n &&
        sql_n && sql_n<=4096 && !st.mode && !st.headers && !sep && !nulltext) {
        size_t eol_n=0;
        uint8_t *eol=end ? read_sql(end,&eol_n) : NULL;
        if (end && !eol) {error="unable to convert command-line options";goto done;}
        /* The read-only probe cannot return an image. Borrow that disjoint
           span for its window, keeping 24 KiB off the stack even if inlined.
           A declined probe finishes before normal execution can write it. */
        int probe=read_window(&db,sql,sql_n,image,result,&st.stdout_n,eol,eol_n);
        free(eol);
        if (probe<0) {error="database changed or engine failure, no changes saved";goto done;}
        if (probe>0) {rc=0;goto output;}
#ifdef _WIN32
        LARGE_INTEGER zero={0};
        if (!SetFilePointerEx(db.handle,zero,NULL,FILE_BEGIN)) {
            error="could not rewind database for full snapshot";
            goto done;
        }
#endif
    }
    error=read_snapshot(&db);
    if (error) goto done;
    uint8_t empty = 0;
    size_t sn = option_n, nn = 0, en = 0;
    uint8_t *sv = options ? options : (sep ? read_sql(sep,&sn) : &empty);
    uint8_t *nv = nulltext ? read_sql(nulltext,&nn) : &empty;
    uint8_t *ev = end ? read_sql(end,&en) : &empty;
    if (!sv || !nv || !ev) {
        if (sep) free(sv);
        if (nulltext) free(nv);
        if (end) free(ev);
        error = "unable to convert command-line options";
        goto done;
    }
    size_t pn = 0;
    Ch *absolute = db_path(db.path);
    uint8_t *pv = absolute ? read_sql(absolute,&pn) : NULL;
    /* For the private mounted CLI only, carry the original filename after
       the canonical path's NUL. Single-path library callers are unchanged.
       No path used to open, compare or save files is taken from this pair. */
    if (pv && db.path && CMP(absolute,db.path)!=0) {
        size_t spelling_n=0;
        uint8_t *spelling=read_sql(db.path,&spelling_n);
        uint8_t *joined=spelling ? realloc(pv,pn+1+spelling_n) : NULL;
        if (joined) {
            pv=joined;
            memcpy(pv+pn+1,spelling,spelling_n);
            pn+=1+spelling_n;
        }
        free(spelling);
    }
    bl_batch_info info = {0};

    int64_t code,now=wall_clock_ms();
    for(;;){
        code = bl_run_mounted(sql, sql_n, db.bytes ? db.bytes : &empty, db.size,
                          result, out_cap, errors, err_cap, image, db_cap, &st, now,
                          sv, sn, nv, nn, ev, en, db.path == NULL, frames, frame_n, pv ? pv : &empty, pn, &info,
                          request,used,writes,writes?LIMIT:0,&io);
        if (blood_last_trap_code()) break;
        if (code==4) {
            uint8_t *larger=NULL;
            if (valid_n(st.stdout_n) && valid_n(st.stderr_n) && valid_n(st.image_n)) {
                if ((size_t)st.stdout_n>out_cap) out_cap=(size_t)st.stdout_n;
                if ((size_t)st.stderr_n>err_cap) err_cap=(size_t)st.stderr_n;
                if ((size_t)st.image_n>db_cap) db_cap=(size_t)st.image_n;
                larger=malloc(out_cap+err_cap+db_cap);
            }
            if (!larger) {
                (void)bl_take_reply(&info,result,0,errors,0,image,0);
                error="could not allocate output buffers";break;
            }
            free(result);
            result=larger;errors=result+out_cap;image=errors+err_cap;
            code=bl_take_reply(&info,result,out_cap,errors,err_cap,image,db_cap);
            if (blood_last_trap_code()) break;
        }
        if(code!=3)break;
        if(!valid_n(st.stderr_n) || count==10){error="invalid file request";break;}
        if(!writes)writes=malloc(LIMIT);
        if(!writes){error="out of memory";break;}
        error=add_mount(mounts,count++,absolute,errors,(size_t)st.stderr_n,readonly,&request,&used);
        if(error)break;
    }
    free(absolute);
    free(pv);
    if (sep) free(sv);
    if (nulltext) free(nv);
    if (end) free(ev);
    if(error)goto done;
    if (blood_last_trap_code() || code < 0 || code > 2 ||
        !valid_n(st.stdout_n) || !valid_n(st.stderr_n) || !valid_n(st.image_n)) {
        error = "engine failure, no changes saved";
        goto done;
    }
    rc = (int)code;
    if(rc<2 && (!valid_n(io.size) || (readonly && io.size) ||
        !stage_mounts(mounts,count,writes,(size_t)io.size))){
        error="attached file changed, no changes saved";goto done;
    }
    if (rc < 2 && (st.image_n || (db.path && !readonly && db.handle == INVALID && info.opened))) {
        if (readonly) error = "attempt to write a readonly database";
        else if (db.path && !save(&db, image, (size_t)st.image_n))
            error = "could not safely replace database (check for concurrent changes, sidecars and permissions)";
    }
    if(!error && rc<2){
        for(size_t k=0;k<count;k++){
            MountedFile *m=mounts+k;
            if(m->replacement && !save(&m->file,m->replacement,m->size)){
                error="could not replace attached database, earlier files may have been saved";
                break;
            }
        }
    }
output: {
    size_t written=0;
#if defined(_WIN32) && defined(BLOODLITE_WINDOWS_TEXT)
    /* Blood reports the first switch to binary stdout in this session.
       Flush any preceding text while CRLF translation is still active. */
    if (io.enabled < 0) {
        int64_t prefix = -(io.enabled+1);
        /* Protocol 6 uses bit 27 for preformatted stderr. The stdout
           prefix remains at most 64 MiB and cannot overlap this flag. */
        if (prefix & INT64_C(134217728)) {
            prefix -= INT64_C(134217728);
            if (fflush(stderr)==EOF || _setmode(_fileno(stderr),_O_BINARY)==-1) {
                error="error stream mode switch failed"; goto done;
            }
        }
        if (prefix>st.stdout_n) { error="invalid output boundary"; goto done; }
        written=(size_t)prefix;
        if (fwrite(result,1,written,stdout)!=written || fflush(stdout)==EOF ||
            _setmode(_fileno(stdout),_O_BINARY)==-1) { error="output mode switch failed"; goto done; }
    }
#endif
    const size_t remaining=(size_t)st.stdout_n-written;
    if (fwrite(result+written, 1, remaining, stdout) != remaining ||
        fflush(stdout) == EOF) error = "output failed";
    if (fwrite(errors, 1, (size_t)st.stderr_n, stderr) != (size_t)st.stderr_n ||
        fflush(stderr) == EOF) error = "error output failed";
    if (rc == 2 && !st.stderr_n) error = "fatal engine error, no changes saved";
}
done:
    for(size_t k=0;k<count;k++){
        if(mounts[k].file.handle!=INVALID)close_file(mounts[k].file.handle);
        free(mounts[k].file.bytes);free(mounts[k].absolute);free(mounts[k].name);
    }
    free(request);free(writes);free(options);
    if (db.handle != INVALID) close_file(db.handle);
    free(frames);
    free(db.bytes);
    free(sql);
    free(result);
    if (error) { fprintf(stderr, "bloodlite: %s\n", error); return 2; }
    return rc;
}
