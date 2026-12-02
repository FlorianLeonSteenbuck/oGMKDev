%bcond_with native

Name:           ogmkdev
Version:        %{version}
Release:        1
Summary:        Lightweight GTK code editor with EditorConfig, project index and debugging
License:        GPL-2.0-or-later
URL:            https://github.com/FlorianLeonSteenbuck/oGMKDev
Source0:        %{name}-%{version}.tar.gz
Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       python3-gobject-cairo
Requires:       typelib-1_0-Gtk-4_0
Requires:       libgtk-4-1
Recommends:     gdb
Suggests:       php-cli
%if %{with native}
BuildRequires:  gcc
%endif

%description
ogmkdev is a code editor with EditorConfig configuration, a project index
(classes, hierarchy, implementations, search in files), PHP 8.0 to 8.6
feature checks, JetBrains-style run configurations and GDB and XDebug
debugging. The editor windows are Howl (libhowl.so, with its Lua files).

%prep
%setup -q

%build
# The library is built by packaging/build-howl.sh (needs LuaJIT sources, see packaging/README.md);
# a tree that already has howl/src/libhowl.so is packaged as it is.
test -f howl/src/libhowl.so || sh packaging/build-howl.sh
# The native part (rpmbuild --with native): the RPython library of the backend, translated with the PyPy 2.7 toolchain
# that PYPY, RPYTHON and PYLIB name in the environment (see native/README.md)
%if %{with native}
sh packaging/build-native.sh
%endif

%install
sh packaging/install-tree.sh %{buildroot} %{_libdir}
# RPM installs the documents itself (%doc, %license); the copy install-tree.sh made is removed, so that
# no document is left in the build root without being packaged.
rm -rf %{buildroot}/usr/share/doc/ogmkdev
%if %{with native}
install -d %{buildroot}%{_libdir}/ogmkdev/native
install -m 0755 native/build/native-lib/*.so %{buildroot}%{_libdir}/ogmkdev/native/
install -d %{buildroot}%{_datadir}/ogmkdev/native/gui %{buildroot}%{_datadir}/ogmkdev/native/backend
install -m 0644 native/gui/*.py %{buildroot}%{_datadir}/ogmkdev/native/gui/
install -m 0644 native/backend/backend.py native/backend/host.py native/backend/host_native.py \
    %{buildroot}%{_datadir}/ogmkdev/native/backend/
install -m 0755 packaging/ogmkdev-native %{buildroot}%{_bindir}/ogmkdev-native
%endif

%files
%license LICENSE
%license howl/LICENSE.md
%doc README.md THIRD_PARTY_NOTICES.md
%{_bindir}/ogmkdev
%{_libdir}/ogmkdev/libhowl.so
%if %{with native}
%{_bindir}/ogmkdev-native
%dir %{_libdir}/ogmkdev/native
%{_libdir}/ogmkdev/native/*.so
%endif
%{_datadir}/ogmkdev
%{_datadir}/applications/ogmkdev.desktop
%{_datadir}/icons/hicolor/scalable/apps/ogmkdev.svg

%changelog
* Thu Nov 26 2026 ogmkdev maintainers <ogmkdev@localhost> - 0.1.1-1
- PHP analysis on the parse tree: feature checks, imports, index symbols and references.
- Find Usages for JSON, BareDown, Markdown and Mustache or Twig templates.
- Preview page in the bottom panel for Markdown, BareDown and image files.
* Wed Nov 25 2026 ogmkdev maintainers <ogmkdev@localhost> - 0.1.0-1
- First package: editor, workspace and project tools, debugging, PHP 8.0 to 8.6 checks.
- The window runs on GTK 4 with Howl as a library (libhowl.so and the Howl Lua files).
