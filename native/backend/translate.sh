#!/bin/sh
#
# Translates the backend into a binary with the PyPy 2.7 translation toolchain (RPython). The RPython entry point is
# backend/target.py, which imports backend.py. The result is build/rpython/target-c.
#
# Defaults, all inside the external folder: the PyPy 2.7 archive unpacked in toolchain/ (PyPy 7.3.23, Python 2.7.18),
# the rpython 0.2.1 package from PyPI in toolchain/rpython-0.2.1, and the py 1.11.0 package in toolchain/pylib.
# Override with PYPY, RPYTHON, PYLIB or OUT.
#
#   sh backend/translate.sh

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
EXTERNAL=$(cd "$HERE/.." && pwd)
PYPY=${PYPY:-$EXTERNAL/toolchain/pypy2.7-v7.3.23-linux64/bin/pypy}
RPYTHON=${RPYTHON:-$EXTERNAL/toolchain/rpython-0.2.1}
PYLIB=${PYLIB:-$EXTERNAL/toolchain/pylib}
OUT=${OUT:-$EXTERNAL/build/rpython}

for path in "$PYPY" "$RPYTHON/rpython/translator/goal/translate.py" "$PYLIB/py" "$HERE/target.py"; do
  if [ ! -e "$path" ]; then
    echo "translate: missing $path (see the README for the toolchain)" >&2
    exit 1
  fi
done

mkdir -p "$OUT"
cd "$OUT"
PYTHONPATH="$PYLIB:$RPYTHON:$HERE" "$PYPY" "$RPYTHON/rpython/translator/goal/translate.py" --batch "$HERE/target.py"
