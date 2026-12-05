#!/bin/sh
# Build the Debian/Ubuntu package: dist/ogmkdev_<version>_<arch>.deb
#   sh packaging/build-howl.sh         first: builds howl/src/libhowl.so (see packaging/README.md)
#   sh packaging/build-deb.sh          (needs dpkg-deb; install with: apt install dpkg-dev)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml")
ARCH=$(dpkg --print-architecture)
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

sh "$HERE/install-tree.sh" "$STAGE"
chmod 0755 "$STAGE"
install -d "$STAGE/DEBIAN"
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: ogmkdev
Version: $VERSION
Section: devel
Priority: optional
Architecture: $ARCH
Maintainer: ogmkdev maintainers <ogmkdev@localhost>
Depends: python3 (>= 3.10), python3-gi, python3-gi-cairo, gir1.2-gtk-4.0, libgtk-4-1
Recommends: gdb
Suggests: php-cli, php-xdebug, gcc
Homepage: https://github.com/FlorianLeonSteenbuck/oGMKDev
Description: lightweight GTK code editor
 ogmkdev is a code editor with EditorConfig configuration, a project index
 (classes, hierarchy, implementations, search in files), PHP 8.0 to 8.6
 feature checks, JetBrains-style run configurations and GDB and XDebug
 debugging. The editor windows are Howl (libhowl.so, with its Lua files).
CONTROL
mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$STAGE" "$ROOT/dist/ogmkdev_${VERSION}_${ARCH}.deb"
echo "built $ROOT/dist/ogmkdev_${VERSION}_${ARCH}.deb"
# the stamp that install-tree.sh wrote into the package: which commit, and whether the tree had uncommitted changes
STAMP_FILE="$STAGE/usr/share/ogmkdev/ogmkdev/_build.py"
if [ -f "$STAMP_FILE" ]; then
  field() { sed -n "s/^$1 = \"\{0,1\}\([^\"# ]*\)\"\{0,1\}.*/\1/p" "$STAMP_FILE"; }
  echo "built from commit $(field COMMIT) ($(field BRANCH)); uncommitted changes: $(field DIRTY), $(field CHANGED) file(s)"
fi
