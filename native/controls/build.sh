#!/bin/sh
#
# Compiles the two controls into shared libraries: libctl_call.so (the GUI calls the backend) and libctl_event.so (the
# backend emits events to the GUI). Plain C with pthreads. The output folder is the first argument (default: this folder).

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-$HERE}
mkdir -p "$OUT"
CC=${CC:-cc}
$CC -O2 -Wall -Wextra -fPIC -pthread -shared -o "$OUT/libctl_call.so" "$HERE/ctl_call.c"
$CC -O2 -Wall -Wextra -fPIC -pthread -shared -o "$OUT/libctl_event.so" "$HERE/ctl_event.c"
echo "built $OUT/libctl_call.so and $OUT/libctl_event.so"
