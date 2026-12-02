#!/bin/sh
#
# Builds the controls (C) and runs the tests of the native proof of concept: the controls through the bridge, the backend
# under CPython, and the GTK window's own check. The Python repository at /home/user/oGMKDev is not touched.
#
#   sh build.sh

set -eu

ROOT=$(cd "$(dirname "$0")" && pwd)
sh "$ROOT/controls/build.sh"

if [ -z "${DISPLAY:-}" ] && command -v xvfb-run > /dev/null 2>&1; then
  RUN="xvfb-run -a"
else
  RUN=""
fi
# The Python that runs the tests and the GUI must have PyGObject with GTK 4: PY=/usr/bin/python3.12 sh build.sh here.
PY=${PY:-python3}
# shellcheck disable=SC2086
$RUN "$PY" -m unittest discover -s "$ROOT/tests" -p "test_*.py"
