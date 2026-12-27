#!/usr/bin/env bash
# Build the optional C adapter. No SQLite dependency.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd -P)"
out="$(realpath -m "${1:-$root/build}")"
mkdir -p "$out"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/src"
cp "$root"/app/src/*.blood "$tmp/src/"
cp "$root/abi/server.blood" "$tmp/src/"
sed 's/"bl_run_batch"/"bl_run_batch","bl_create","bl_release","bl_invoke","bl_complete","bl_transcode","bl_project","bl_key","bl_append","bl_integer_text","bl_input","bl_next_bind","bl_send"/' "$root/app/package.blood" >"$tmp/package.blood"
if [[ "${2:-}" == "windows" ]];then
    bash "$root/build-win.sh" "$tmp" bloodlite "$out/compat-engine.obj"
else
    (cd "$tmp" && blood check && blood build bloodlite --release --opt 3 --emit staticlib -o "$tmp/engine.a")
    "${CC:-cc}" -std=c11 -O2 -Wall -Wextra -pthread -c "$root/abi/compat.c" -o "$tmp/compat.o"
    ar rcs "$tmp/engine.a" "$tmp/compat.o"
    # Keep related adapter routines in the same range of executable pages.
    # Preserve the normal archive on non-GNU linkers and cross builds.
    if [[ "$(uname -s)" == Linux && "${BLOODLITE_LAYOUT:-1}" != 0 ]] &&
       ld --version 2>/dev/null | grep -q '^GNU ld '; then
        ld -r -u sqlite3_open -T "$root/abi/adapter.ld" -o "$tmp/adapter.o" "$tmp/engine.a"
        ar rcs "$tmp/adapter.a" "$tmp/adapter.o"
        cp "$tmp/adapter.a" "$out/libbloodlite_compat.a"
    else
        cp "$tmp/engine.a" "$out/libbloodlite_compat.a"
    fi
    cp "$root/abi/sqlite3.h" "$out"
fi
