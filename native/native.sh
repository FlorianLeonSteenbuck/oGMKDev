#!/bin/sh
#
# Assembles the native libraries in build/native-lib: the two controls, the RPython backend library (build/rpython-lib,
# from backend/translate_lib.sh) and the glue that registers the backend with the call control. The Python side loads them
# from there with OGM_CONTROLS=build/native-lib.

set -eu

ROOT=$(cd "$(dirname "$0")" && pwd)
OUT=$ROOT/build/native-lib
mkdir -p "$OUT"
sh "$ROOT/controls/build.sh" "$OUT"
cp "$ROOT/build/rpython-lib/libtarget_lib-c.so" "$OUT/"
gcc -O2 -Wall -Wextra -fPIC -shared -I"$ROOT/controls" -o "$OUT/libbackend_glue.so" "$ROOT/backend/glue/backend_glue.c" \
  -L"$OUT" -ltarget_lib-c -lctl_call -lctl_event -Wl,-rpath,'$ORIGIN'
echo "native libraries in $OUT"
