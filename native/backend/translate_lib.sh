#!/bin/sh
#
# Translates backend/target_lib.py with the PyPy 2.7 toolchain (RPython) into a shared library, build/rpython-lib/
# libtarget_lib-c.so, which exports ogm_todo_scan and rpython_startup_code. Defaults are the toolchain folders inside the
# external folder (see backend/translate.sh); override with PYPY, RPYTHON, PYLIB or OUT.

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
EXTERNAL=$(cd "$HERE/.." && pwd)
PYPY=${PYPY:-$EXTERNAL/toolchain/pypy2.7-v7.3.23-linux64/bin/pypy}
RPYTHON=${RPYTHON:-$EXTERNAL/toolchain/rpython-0.2.1}
PYLIB=${PYLIB:-$EXTERNAL/toolchain/pylib}
OUT=${OUT:-$EXTERNAL/build/rpython-lib}

mkdir -p "$OUT"
cd "$OUT"
PYTHONPATH="$PYLIB:$RPYTHON:$HERE" "$PYPY" "$RPYTHON/rpython/translator/goal/translate.py" --batch --shared "$HERE/target_lib.py"
