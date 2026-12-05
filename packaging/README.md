# Packaging

The packages contain the Python package, the starter, the desktop entry, and Howl as a library:
`libhowl.so` (built from `howl/` by `build-howl.sh`) and Howl's Lua files. The library is for the
machine it was built on, so the packages are per architecture.

Build order:

| Step | Command | Output |
|---|---|---|
| 1. Howl library | `sh packaging/build-howl.sh` | `howl/src/libhowl.so`, `howl/src/howl` |
| 2a. Debian, Ubuntu | `sh packaging/build-deb.sh` | `dist/ogmkdev_<version>_<arch>.deb` |
| 2b. openSUSE (and Fedora-style) | `sh packaging/build-rpm.sh` | `dist/rpmbuild/RPMS/<arch>/ogmkdev-<version>-1.<arch>.rpm` |

`build-howl.sh` needs the LuaJIT 2.1 sources: set `LUAJIT_SRC` to an unpacked tree, or put one in
`build/howl-deps/luajit-src/luajit-*/`, or enable a `deb-src` entry so that `apt-get source luajit`
works. It also needs `gcc`, `make`, `pkg-config`, `git` and the GTK 4 development files
(`libgtk-4-dev`, `gir1.2-gtk-4.0` for the runtime).

## What a build packages, and which commit that was

**The build does not check out git.** `build-deb.sh` copies the working tree, and `build-rpm.sh` makes its source archive from the
working tree as it is (`.git`, `dist`, `kdevelop` and the native toolchain are left out). A file that is modified or new, committed
or not, is in the package; a commit that is not in the working tree (another branch, a `git pull` that was not done) is not. If
the package lacks a change, the tree it was built from lacked it.

So every package carries a **build stamp**, `ogmkdev/_build.py`, written by `packaging/build-stamp.sh` (not kept in git):

```python
COMMIT = "1873a30c64b4"            # the commit that was checked out when the package was built
BRANCH = "main"
DIRTY = True                       # True: the tree had changes the commit does not have
CHANGED = 3                        # how many modified, staged or new files
BUILT = "2026-12-05T01:02:03Z"
```

The About dialog (Help > About: the version line and the Build line) and `ogmkdev --version` show it, for example
`ogmkdev 0.1.3 (1873a30c64b4 on main, with 3 uncommitted changes, built 2026-12-05 01:02:03 UTC)`. `build-rpm.sh` and
`build-deb.sh` print it too. For a clean package build from the commit you want: `git status` shows nothing, then build.
The stamp lives only in the package: the working tree is never stamped, a checkout that is run directly asks git.

Install:

```bash
sudo apt install ./dist/ogmkdev_0.1.3_amd64.deb                  # Debian, Ubuntu
sudo zypper install ./dist/rpmbuild/RPMS/x86_64/ogmkdev-0.1.3-1.x86_64.rpm   # openSUSE
```

The layout is the same for both packages (`packaging/install-tree.sh`):

- `/usr/bin/ogmkdev`: the starter. It sets `OGMKDEV_HOWL_LIBRARY` and `OGMKDEV_HOWL_ROOT` and runs the
  frame with the first Python 3 that has GTK 4 (`python3 -m ogmkdev.frame`).
- `/usr/lib/ogmkdev/libhowl.so` (the Debian package), or `/usr/lib64/ogmkdev/libhowl.so` (the RPM on 64-bit
  systems, where `install-tree.sh` gets the library directory `%{_libdir}`): Howl as a library.
- `/usr/share/ogmkdev/ogmkdev`: the Python package, with the icon theme of the frame (`icons/ogmkdev`: symbolic SVGs, no system
  icon theme is needed); `/usr/share/ogmkdev/howl`: Howl's `lib`, `bundles`, `share` and `fonts`.
- The desktop entry, the logo and the documentation.

Build dependencies: `dpkg-dev` for the `.deb`; `rpm-build` (openSUSE) for the `.rpm`.
The `.deb` build is tested here: the installed layout was checked by running the starter from an
unpacked package on Xvfb.
The `.rpm` is built by `build-rpm.sh` with rpmbuild: checked on Ubuntu 24.04 (rpmbuild 4.18), where the package
builds and the frame starts from the extracted tree. It has not been installed on openSUSE, and CI does not
build it.
