#!/usr/bin/env bash
# Build the two Linux x86-64 command-line hosts using the same Blood IR.
# Usage: bash host/build-linux.sh DESTINATION
# Needs Blood 0.0.28, clang + LLVM 21 tools and LLD, clang profile runtime, python3,
# a C compiler and Zig 0.15.2. The reference database engine is not used.
set -euo pipefail
test "$#" -eq 1
out=$(realpath -m "$1")
root=$(cd "$(dirname "$0")/.." && pwd -P)
mkdir -p "$out"
cd "$root"
export LC_ALL=C TZ=UTC PYTHONDONTWRITEBYTECODE=1
export BLOOD_CC="${BLOOD_CC:-$(command -v clang)}" BLOOD_CPU=x86-64
blood="${BLOOD:-blood}"
prof="${BLOODLITE_PROFILE_RT:-$("$BLOOD_CC" -print-resource-dir)/lib/linux/libclang_rt.profile-x86_64.a}"
if [[ ! -r "$prof" && -z "${BLOODLITE_PROFILE_RT:-}" ]];then
    prof=/usr/lib/llvm-21/lib/clang/21/lib/linux/libclang_rt.profile-x86_64.a
fi
[[ -r "$prof" ]] || { echo "Set BLOODLITE_PROFILE_RT to libclang_rt.profile-x86_64.a" >&2; exit 1; }
scratch=$(mktemp -d "$out/profile.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
(cd app && "$blood" build bloodlite --emit staticlib --emit-ir -o "$scratch/ir")
llvm-link "$scratch"/ir/*.ll -o "$scratch/all.bc"
api=bl_run,bl_run_at,bl_run_session,bl_run_batch,bl_run_batch_info,bl_run_mounted,bl_point_window,bl_point_window_eol,bl_take_reply,blood_last_trap_code
opt -passes='internalize,globaldce' -internalize-public-api-list="$api" -o "$scratch/kept.bc" "$scratch/all.bc"
flags=(-march=x86-64 -O2 -Wno-override-module -ffunction-sections -fdata-sections)
"$BLOOD_CC" "${flags[@]}" -fprofile-generate -ftemporal-profile -c "$scratch/kept.bc" -o "$scratch/counters.o"
cc -std=c11 -O2 host/cli.c "$scratch/counters.o" -Wl,-u,__llvm_profile_runtime "$prof" -lpthread -ldl -lm -o "$scratch/collect"
# Retain a trace per launch in deterministic workload order.
python3 host/profile_sql.py "$scratch/collect" "$scratch"
# Parallel merging can reorder temporal traces as the CPU count changes.
llvm-profdata merge --num-threads=1 -o "$scratch/sql.profdata" "$scratch"/raw-*.profraw
llvm-profdata show "$scratch/sql.profdata"
# Use the same training runs to group functions reached during startup.
# Regenerate the order for each build because internal names include hashes.
llvm-profdata order -o "$scratch/startup.trace" "$scratch/sql.profdata"
"$BLOOD_CC" "${flags[@]}" -fprofile-use="$scratch/sql.profdata" -Werror=backend-plugin -c "$scratch/kept.bc" -o "$out/cli-linux.o"
# Inlining can remove functions listed in the earlier instrumented build.
nm --defined-only --format=posix "$out/cli-linux.o" > "$scratch/defined"
awk '
    NR == FNR { if ($2 == "t" || $2 == "T") defined[$1] = 1; next }
    $1 in defined && !seen[$1]++ { print $1 }
' "$scratch/defined" "$scratch/startup.trace" > "$scratch/startup.order"
for entry in bl_point_window bl_run_mounted; do
    grep -Fxq "$entry" "$scratch/startup.order" || {
        echo "Missing $entry in CLI startup profile" >&2
        exit 1
    }
done
cc -std=c11 -O2 -Wall -Wextra -fstack-usage -ffunction-sections -fdata-sections -c host/cli.c -o "$scratch/host.o"
# GCC can inline read_window into main. Clang may keep it separate.
# Check the combined frame sizes in either case.
awk -F '\t' '
    $1 ~ /:(main|read_window)([.].*)?$/ {
        if ($2 !~ /^[0-9]+$/ || $3 == "dynamic") invalid = 1
        if ($1 ~ /:main$/) { entry = $2; found = 1 }
        else if ($2 > window) window = $2
    }
    END { exit !(found && !invalid && entry + window <= 8192) }
' "$scratch/host.su" || {
    echo 'Missing stack bound or main and read_window frames exceed 8 KiB' >&2
    exit 1
}
"$BLOOD_CC" -fuse-ld=lld "$scratch/host.o" "$out/cli-linux.o" -Wl,--gc-sections,-z,relro,-z,now,--as-needed \
    -Xlinker "--symbol-ordering-file=$scratch/startup.order" -lpthread -ldl -lm -o "$out/dynamic"
"${ZIG:-zig}" cc -target x86_64-linux-musl -static -std=c11 -O2 -Wall -Wextra host/cli.c "$out/cli-linux.o" -lpthread -ldl -lm -o "$out/bloodlite"
for exe in "$out/dynamic" "$out/bloodlite";do
    nm "$exe" > "$scratch/exports"
    if grep -Eq '(__llvm_profile|__profc_|__profd_|__llvm_prf)' "$scratch/exports";then
        echo "Instrumentation left in $exe" >&2
        exit 1
    fi
    "$exe" -version
done
