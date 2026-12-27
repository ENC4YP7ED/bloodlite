/* Invariant check for independently generated draws across resets and connections. */
#include "sqlite3.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    sqlite3_int64 previous = 0;
    unsigned char old[24] = {0};
    for (int c = 0; c < 4; ++c) {
        sqlite3 *db = 0;
        sqlite3_stmt *st = 0;
        assert(sqlite3_open(":memory:", &db) == SQLITE_OK);
        assert(sqlite3_prepare_v2(db, "SELECT random(),randomblob(?1)", -1, &st, 0) == SQLITE_OK);
        assert(sqlite3_bind_int(st, 1, 24) == SQLITE_OK);
        for (int i = 0; i < 128; ++i) {
            assert(sqlite3_step(st) == SQLITE_ROW);
            assert(sqlite3_column_type(st, 0) == SQLITE_INTEGER);
            assert(sqlite3_column_type(st, 1) == SQLITE_BLOB);
            sqlite3_int64 n = sqlite3_column_int64(st, 0);
            const void *b = sqlite3_column_blob(st, 1);
            assert(n != INT64_MIN && b && sqlite3_column_bytes(st, 1) == 24);
            if (i || c) {
                assert(n != previous);
                assert(memcmp(old, b, sizeof old));
            }
            previous = n;
            memcpy(old, b, sizeof old);
            assert(sqlite3_step(st) == SQLITE_DONE);
            assert(sqlite3_reset(st) == SQLITE_OK);
        }
        assert(sqlite3_finalize(st) == SQLITE_OK);
        assert(sqlite3_close(db) == SQLITE_OK);
    }
    puts("512 integer/blob samples across 4 connections passed");
    return 0;
}
