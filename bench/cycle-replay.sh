#!/usr/bin/env bash
# Run in a scratch directory with CPU affinity already set if desired.
# Arguments are folders containing sqlite3.h and libbloodlite_compat.a for both builds.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
sqlite_header=${1:?directory containing sqlite3.h}
oracle=$(realpath "${2:?reference SQLite shared object}")
baseline=${3:?baseline BloodLite adapter directory}
candidate=${4:?candidate BloodLite adapter directory}
ccflags=(-std=c11 -O2 -Wall -Wextra -Werror)
cc "${ccflags[@]}" -I"$sqlite_header" "$here/cycle_client.c" "$oracle" -lpthread -ldl -lm -o cycle-sqlite
cc "${ccflags[@]}" -I"$baseline" "$here/cycle_client.c" "$baseline/libbloodlite_compat.a" -lpthread -ldl -lm -o cycle-baseline
cc "${ccflags[@]}" -I"$candidate" "$here/cycle_client.c" "$candidate/libbloodlite_compat.a" -lpthread -ldl -lm -o cycle-candidate
python3 "$here/cycles.py" ./cycle-sqlite ./cycle-baseline ./cycle-candidate cycles.json
