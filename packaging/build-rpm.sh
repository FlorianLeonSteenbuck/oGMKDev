#!/bin/sh
# Build the openSUSE (and Fedora-style) package: dist/rpmbuild/RPMS/<arch>/ogmkdev-<version>-1.<arch>.rpm
#   sh packaging/build-howl.sh          first: builds howl/src/libhowl.so (see packaging/README.md)
#   sh packaging/build-rpm.sh           (needs rpmbuild; openSUSE: sudo zypper install rpm-build)
#   sh packaging/build-rpm.sh --native  also builds the native part (native/): the RPython library of the backend, the glue and
#                                       the controls. It needs gcc and the PyPy 2.7 toolchain (PYPY, RPYTHON and PYLIB, see
#                                       native/README.md). The package then holds the native libraries in %{_libdir}/ogmkdev/
#                                       native, the native Python files in %{_datadir}/ogmkdev/native, and ogmkdev-native.
#   --nodeps                            skips rpmbuild's check of the build requirements, for a system whose gcc has no RPM
#                                       package (a compiler installed by hand or by another distribution)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
WITH=""
NODEPS=""
for argument in "$@"; do
  case "$argument" in
    --native) WITH="--with native" ;;
    --nodeps) NODEPS="--nodeps" ;;
    *) echo "usage: sh packaging/build-rpm.sh [--native] [--nodeps]" >&2; exit 2 ;;
  esac
done
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml")
TOP="$ROOT/dist/rpmbuild"
mkdir -p "$TOP/SOURCES" "$TOP/SPECS"
# This build does not check out anything: the source archive is the working tree as it is now (modified and new files included,
# .git left out). So the archive carries a stamp of the tree it was made from, which the About dialog shows.
STAMP=$(mktemp -d)
trap 'rm -rf "$STAMP"' EXIT
mkdir -p "$STAMP/ogmkdev"
sh "$HERE/build-stamp.sh" "$ROOT" > "$STAMP/ogmkdev/_build.py"
rm -f "$TOP/SOURCES/ogmkdev-$VERSION.tar" "$TOP/SOURCES/ogmkdev-$VERSION.tar.gz"
tar cf "$TOP/SOURCES/ogmkdev-$VERSION.tar" \
    --exclude=./dist --exclude=./.git --exclude=./kdevelop --exclude=./native/toolchain --exclude=./native/build \
    --exclude=__pycache__ --exclude=./ogmkdev/_build.py \
    --transform "s,^\.,ogmkdev-$VERSION," -C "$ROOT" .
tar rf "$TOP/SOURCES/ogmkdev-$VERSION.tar" --transform "s,^,ogmkdev-$VERSION/," -C "$STAMP" ogmkdev/_build.py
gzip -f "$TOP/SOURCES/ogmkdev-$VERSION.tar"
field() { sed -n "s/^$1 = \"\{0,1\}\([^\"# ]*\)\"\{0,1\}.*/\1/p" "$STAMP/ogmkdev/_build.py"; }
echo "building from commit $(field COMMIT) ($(field BRANCH)); uncommitted changes: $(field DIRTY), $(field CHANGED) file(s)"
cp "$HERE/ogmkdev.spec" "$TOP/SPECS/"
rpmbuild --define "_topdir $TOP" --define "version $VERSION" ${WITH:+$WITH} ${NODEPS:+$NODEPS} -ba "$TOP/SPECS/ogmkdev.spec"
