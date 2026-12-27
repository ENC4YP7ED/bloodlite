#!/usr/bin/env bash
# Identical client source, reference CLI development files are external.
set -euo pipefail
if [ "$#" -ne 5 ];then echo "usage: roundtrip.sh reference-headers reference-lib previous-compat candidate-compat output" >&2; exit 2;fi
base=$(cd "$(dirname "$0")" && pwd)
inc=$(realpath "$1");so=$(realpath "$2");old=$(realpath "$3");d=$(realpath "$4")
flags=(-std=c11 -O2 -Wall -Wextra -Werror)
cc "${flags[@]}" -I"$inc" "$base/roundtrip.c" "$so" -lpthread -ldl -lm -o "$d/rt-ref"
cc "${flags[@]}" -I"$old" "$base/roundtrip.c" "$old/libbloodlite_compat.a" -lpthread -ldl -lm -o "$d/rt-old"
cc "${flags[@]}" -I"$d" "$base/roundtrip.c" "$d/libbloodlite_compat.a" -lpthread -ldl -lm -o "$d/rt-new"
python3 "$base/roundtrip.py" "$d/rt-ref" "$d/rt-old" "$d/rt-new" "$5"
