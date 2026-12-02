#!/bin/sh
#
# Compiles the MoonScript of Howl to LuaJIT bytecode for the native build. The sources are the repository's howl/ tree
# (OGMKDEV_REPO, default /home/user/oGMKDev); the repository is not changed. The output is a copy of Howl's runtime tree
# (lib, bundles, fonts, share) in which every .moon file has a sibling .bc: Howl's loader takes the .bc over the source,
# so the frame does not compile MoonScript when it starts. Specs (*_spec.moon) are not compiled, as in Howl's own step.
#
# Needs the howl binary of the repository (howl/src/howl, built by packaging/build-howl.sh there). Run from anywhere:
#
#   sh howl/compile-howl.sh
#   OGMKDEV_HOWL_ROOT=build/howl-compiled python3 -m ogmkdev.frame --folder samples/shop   # the frame on the compiled tree

set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
NATIVE=$(cd "$HERE/.." && pwd)
REPO=${OGMKDEV_REPO:-/home/user/oGMKDev}
TREE=$REPO/howl
HOWL=$TREE/src/howl
OUT=${OGMKDEV_HOWL_COMPILED:-$NATIVE/build/howl-compiled}

if [ ! -x "$HOWL" ]; then
  echo "compile-howl: $HOWL is missing: build the repository's Howl first (packaging/build-howl.sh)" >&2
  exit 1
fi

rm -rf "$OUT"
mkdir -p "$OUT"
for part in lib bundles fonts share; do
  cp -R "$TREE/$part" "$OUT/$part"
done
(
  cd "$OUT"
  find lib bundles -name '*.moon' ! -name '*_spec.moon' -print0 \
    | xargs -0 -n 40 "$HOWL" --compile > /dev/null
)
echo "compiled $(find "$OUT/lib" "$OUT/bundles" -name '*.bc' | wc -l) Howl files into $OUT"
