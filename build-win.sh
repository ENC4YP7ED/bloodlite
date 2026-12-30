#!/usr/bin/env bash
# Build the Windows x64 COFF object for a Blood FFI package.
# Usage: bash build-win.sh SOURCE_DIR PACKAGE OUTPUT.obj
# Requires Blood 0.0.28 + LLVM 21 tools on PATH, or this checkout's env.sh.
set -euo pipefail
if (( $# != 3 )); then
  echo "usage: $0 SOURCE_DIR PACKAGE OUTPUT.obj" >&2
  exit 64
fi
root="$(cd "$(dirname "$0")" && pwd -P)"
if [[ -f "$root/env.sh" && -x "$root/tools/blood/blood" ]]; then
  source "$root/env.sh"
fi
src=$(realpath "$1")
name="$2"
out=$(realpath -m "$3")
[[ -f "$src/package.blood" && "$out" == *.obj ]] || { echo "Expected package.blood and .obj output" >&2; exit 64; }
mkdir -p "$(dirname "$out")"
blood="${BLOOD:-blood}"
export BLOOD_CC="${BLOOD_CC:-$(command -v clang)}" BLOOD_CPU=x86-64
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
cd "$src"
"$blood" check
"$blood" build "$name" --emit cdylib --emit-ir --target x86_64-pc-windows-msvc -o "$tmp/ir"
# Preserve the actual exported ABI and aliases also referenced by COFF directives.
api="$(sed -nE 's/^define dllexport [^@]*@([A-Za-z0-9_]+)\(.*/\1/p; s/^!.+alternatename:[^=]+=([^"]+)".*/\1/p' "$tmp"/ir/*.ll | LC_ALL=C sort -u | paste -sd,)"
test -n "$api"
llvm-link "$tmp"/ir/*.ll -o "$tmp/all.bc"
# Optimize the standalone Windows CLI for size to keep cold launches light.
level=2
if [[ "$name" == bloodlite && ! -f "$src/src/server.blood" ]]; then level=z; fi
opt -passes="internalize,globaldce,default<O$level>,globaldce" -internalize-public-api-list="$api" "$tmp/all.bc" -o "$tmp/engine.bc"
"$BLOOD_CC" --target=x86_64-pc-windows-msvc -march=x86-64 -O"$level" -Wno-override-module -ffunction-sections -fdata-sections -c "$tmp/engine.bc" -o "$tmp/engine.obj"
llvm-readobj --coff-directives "$tmp/engine.obj"
cp "$tmp/engine.obj" "$out"
sha256sum "$out"
