#ifndef BLOODLITE_H
#define BLOODLITE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum bl_mode {
    BL_LIST = 0, BL_CSV = 1, BL_JSON = 2, BL_QUOTE = 3, BL_TABS = 4
};

/* Zero-initialize, then set the five input fields before each call. */
typedef struct bl_status {
    int64_t stdout_n, stderr_n, image_n; /* output byte counts */
    int64_t mode;      /* enum bl_mode */
    int64_t headers;   /* nonzero to print column headings */
    int64_t source;    /* 0 for stdin, otherwise the SQL argument index */
    int64_t bail;      /* nonzero to stop on the first error */
    int64_t readonly;  /* nonzero to reject changes */
} bl_status;

/*
 * Synchronous, whole-script API. All buffers are caller-owned, disjoint,
 * and sized in bytes. Pass a zero-length data slice for a new database.
 * Results have explicit lengths and need no NUL terminator.
 * 0 = success, 1 = SQL error, 2 = fatal error. For 0 and 1, a positive
 * image_n indicates a replacement image, including changes committed
 * before a later SQL error. Never persist output after a runtime trap.
 */
int64_t bl_run(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status);
/* Same API with a fixed UTC millisecond clock for the script. */
int64_t bl_run_at(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status, int64_t now_ms);
int64_t bl_run_session(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status, int64_t now_ms,
               const uint8_t *separator, size_t separator_n,
               const uint8_t *nulltext, size_t nulltext_n,
               const uint8_t *newline, size_t newline_n, int64_t memory_only);
/* frames alternates signed argv index and UTF-8 byte count. Negative indices
 * are startup commands. Zero is stdin. Pass one concatenated SQL buffer. */
int64_t bl_run_batch(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status, int64_t now_ms,
               const uint8_t *separator, size_t separator_n,
               const uint8_t *nulltext, size_t nulltext_n,
               const uint8_t *newline, size_t newline_n, int64_t memory_only,
               const int64_t *frames, size_t frames_n, const uint8_t *path, size_t path_n);
/* Reports whether the parsed batch accessed the main database, including
 * batches with a leading shell command and a subsequent query. */
typedef struct bl_batch_info { int64_t opened; } bl_batch_info;
int64_t bl_run_batch_info(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status, int64_t now_ms,
               const uint8_t *separator, size_t separator_n,
               const uint8_t *nulltext, size_t nulltext_n,
               const uint8_t *newline, size_t newline_n, int64_t memory_only,
               const int64_t *frames, size_t frames_n, const uint8_t *path, size_t path_n,
               bl_batch_info *info);
/* Private CLI protocol. Return 3 requests the UTF-8 path in errors.
 * enabled values: 0 disables file mounts, 1 permits them with portable
 * shell semantics, 2 permits them with native Windows text semantics.
 * 3 adds the Windows stdout mode boundary. 4 (portable) and 5 (text)
 * allow an exact-size second copy when the initial buffers are too small.
 * 6 adds independently formatted stderr to 5. On a negative enabled
 * reply, decode -(enabled+1) as the text stdout prefix byte count with
 * bit 27 reserved for raw stderr. Strip this flag before using the count.
 * Ordered CLI frames use action 22 for -echo without an option payload.
 * Return 4 puts a one-use ticket in info.opened. Sizes are in status.
 * A failed transfer returns -1, with no valid output. Use bl_take_reply once, also on allocation failure, to release the ticket.
 * A request does not authorize committing any buffer from that call. */
typedef struct bl_mount_info {int64_t enabled, size;} bl_mount_info;
int64_t bl_run_mounted(const uint8_t *sql, size_t sql_n,
               const uint8_t *data, size_t data_n,
               uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap,
               uint8_t *image, size_t image_cap,
               bl_status *status, int64_t now_ms,
               const uint8_t *separator, size_t separator_n,
               const uint8_t *nulltext, size_t nulltext_n,
               const uint8_t *newline, size_t newline_n, int64_t memory_only,
               const int64_t *frames, size_t frames_n, const uint8_t *path, size_t path_n,
               bl_batch_info *info,
               const uint8_t *files, size_t files_n, uint8_t *saved, size_t saved_n,
               bl_mount_info *io);
int64_t bl_take_reply(bl_batch_info *info, uint8_t *result, size_t result_cap,
               uint8_t *errors, size_t errors_cap, uint8_t *image, size_t image_cap);
int32_t blood_last_trap_code(void);

#ifdef __cplusplus
}
#endif
#endif
