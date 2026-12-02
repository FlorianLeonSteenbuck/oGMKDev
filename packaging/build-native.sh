#!/bin/sh
# Builds the native part of ogmkdev from native/ (see native/README.md): the RPython library of the backend, translated with
# the PyPy 2.7 toolchain; the glue that registers its functions with the two controls; and the controls. The output is in
# native/build/native-lib. Then the native checks run: the library answers its calls, and the services it runs answer too.
#
# The toolchain is not in the repository. Name its folders with PYPY (the pypy binary), RPYTHON (the rpython folder) and
# PYLIB (the py library folder), or put the three in native/toolchain (pypy2.7-v7.3.23-linux64, rpython-0.2.1, pylib).
# gcc is needed for the glue and the controls; PY names the Python that runs the checks (default python3).
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
NATIVE="$ROOT/native"
PY=${PY:-python3}
if [ ! -x "${PYPY:-$NATIVE/toolchain/pypy2.7-v7.3.23-linux64/bin/pypy}" ]; then
  echo "build-native: the PyPy 2.7 toolchain is missing; set PYPY, RPYTHON and PYLIB (see native/README.md)" >&2
  exit 1
fi

sh "$NATIVE/backend/translate_lib.sh"
sh "$NATIVE/native.sh"
OGM_CONTROLS="$NATIVE/build/native-lib" "$PY" "$NATIVE/gui/native_check.py"
OGM_HOST=native OGM_CONTROLS="$NATIVE/build/native-lib" "$PY" "$NATIVE/gui/services_check.py"
echo "built $NATIVE/build/native-lib"
