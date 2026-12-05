#!/bin/sh
# Prints the build stamp of a source tree as a Python module (the package's ogmkdev/_build.py): the commit the package is built
# from, and whether the tree had changes that the commit does not have. The packages are built from the working tree, not from
# a checkout of a commit (the build never runs git checkout), so a file that is modified or new ends up in the package: the
# stamp says so ("dirty").
#   sh packaging/build-stamp.sh [TREE]       TREE defaults to the repository of this script; without git the stamp is empty
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
TREE=${1:-$HERE}

COMMIT=""
BRANCH=""
COMMIT_DATE=""
DIRTY="None"
CHANGED=0
if COMMIT=$(git -C "$TREE" rev-parse --short=12 HEAD 2>/dev/null); then
  BRANCH=$(git -C "$TREE" rev-parse --abbrev-ref HEAD 2>/dev/null || true)
  COMMIT_DATE=$(git -C "$TREE" log -1 --format=%cI HEAD 2>/dev/null || true)
  # modified, staged and new files count; ignored ones do not (the stamp file itself is one)
  if STATUS=$(git -C "$TREE" status --porcelain 2>/dev/null); then
    CHANGED=$(printf '%s\n' "$STATUS" | awk 'NF && $NF != "ogmkdev/_build.py" { n++ } END { print n + 0 }')
    if [ "$CHANGED" -gt 0 ]; then DIRTY="True"; else DIRTY="False"; fi
  fi
else
  COMMIT=""
fi
BUILT=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# a value inside a Python string: backslashes and quotes are escaped
quote() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

cat <<STAMP
"""The build stamp: which tree this package was built from (written by packaging/build-stamp.sh, read by ogmkdev/buildinfo.py)."""

COMMIT = "$(quote "$COMMIT")"          # the commit that was checked out when the package was built; empty without git
BRANCH = "$(quote "$BRANCH")"
COMMIT_DATE = "$(quote "$COMMIT_DATE")"
DIRTY = $DIRTY                         # True: the tree had changes the commit does not have; None: not known
CHANGED = $CHANGED                     # how many modified, staged or new files
BUILT = "$BUILT"
STAMP
