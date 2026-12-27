#!/usr/bin/env bash
# Build in an isolated writable copy; no external oracle or real database required.
set -euo pipefail
export TZ=UTC LC_ALL=C
root=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
blood="${BLOOD:-blood}"
"$blood" --version
mkdir -p "$tmp/app/src"
cp "$root/app/package.blood" "$tmp/app/"
cp "$root"/app/src/*.blood "$tmp/app/src/"
(cd "$tmp/app" && "$blood" check && "$blood" test && "$blood" build bloodlite --release --opt 3 --emit staticlib -o "$tmp/engine.a")
"${CC:-cc}" -O2 "$root/host/cli.c" "$tmp/engine.a" -lpthread -ldl -lm -o "$tmp/bloodlite"
out=$("$tmp/bloodlite" :memory: "CREATE TABLE t(k INTEGER PRIMARY KEY, s TEXT); INSERT INTO t VALUES(1,'ok'); SELECT * FROM t;")
test "$out" = '1|ok'
printf 'source smoke: %s
' "$out"
