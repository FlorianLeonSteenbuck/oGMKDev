"""Analysis in the frame: Problems (diagnostics of the open file, inspections of the folder), the
index (hierarchy, definitions, implementations), and the preferences dialog. Uses the backend
modules diagnostics, index, settings and editorconfig; no GUI code there."""

from __future__ import annotations

import hashlib
import os
from typing import Dict, List, Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from .. import diagnostics, docblocks, editorconfig, index as index_module, indexbuild, languages, todos  # noqa: E402
from .. import templates  # noqa: E402
from .. import settings as settings_module  # noqa: E402
from ..settings import SettingsStore, appearance_mode  # noqa: E402
from .. import overview, resources  # noqa: E402
from .. import syntax as syntax_module  # noqa: E402
from ..outcome import Failure  # noqa: E402
from ..workspace import Workspace  # noqa: E402
from .index_view import IndexView  # noqa: E402
from .resources_view import ResourcesView  # noqa: E402
from .panels import _scrolled  # noqa: E402
from .settings_dialog import SettingsDialog  # noqa: E402


_HOWL_KINDS = {"error": "error", "warning": "warning", "hint": "hint"}


def _read_lines(path: str) -> List[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read().split("\n")
    except OSError:
        return []


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _cache_path(folder: str) -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    digest = hashlib.sha1(os.path.abspath(folder).encode("utf-8")).hexdigest()
    return os.path.join(base, "ogmkdev", "index", digest + ".json")


class AnalysisMixin:
    """Window methods; uses ``workspace``, ``folder``, ``area``, ``bottom``, ``left``, ``open_file``."""

    # ----------------------------------------------------------- settings

    def _settings_for(self, path: Optional[str]) -> editorconfig.EditorSettings:
        properties = SettingsStore(self.folder).effective_for(path or self.folder)
        return editorconfig.settings_from_properties(properties)

    def publish_templates(self, path: str) -> None:
        """The code templates of a file for Ctrl+Space in its Howl editor: the built-in templates of its
        language and dialect, then the EditorConfig ones, which replace built-in templates of the same trigger."""
        settings = self._settings_for(path)
        detection = languages.detect(path, settings.custom)
        registry = templates.registry_for(detection.language, detection.dialect, settings.custom, detection.template)
        rows = templates.howl_rows(registry)
        if detection.template is None:  # the parts of a file in other languages (a PHP heredoc named SQL) have their own
            text = self.editors.text(path)
            parts = templates.part_rows(detection.language, text if text is not None else _read_text(path))
            if parts:
                rows = f"{rows}\n{parts}" if rows else parts
        self.editors.templates(path, rows)

    # ------------------------------------------------------- doc comments

    def generate_doc_comment(self) -> None:
        """Inserts the doc comment of the declaration on the cursor line (or the next lines), built from
        its signature: the parameters, the return type and, for a class, its properties."""
        status = self.editors.status()
        if not status:
            self.set_status("no editor has the focus")
            return
        path = status["path"]
        if status["modified"]:
            self.set_status("save the file first: the doc comment is generated from the saved text")
            return
        detection = languages.detect(path, self._settings_for(path).custom)
        family = docblocks.family_of(detection.language)
        if family is None:
            self.set_status("doc comments are generated for PHP, JavaScript, TypeScript and Python")
            return
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        block = docblocks.generate(text, status["line"], family)
        if block is None:
            self.set_status("no function, method or class declaration on this line or the next lines")
            return
        if not self.editors.insert_before(path, block.line, block.text + "\n"):
            self.set_status("the doc comment could not be inserted")
            return
        self.set_status(f"doc comment inserted above line {block.line}: save the file to keep it")

    # ---------------------------------------------------------- problems

    def _set_problems(self, rows: List[tuple]) -> None:
        self.problems_store.clear()
        for severity, message, where, target in rows:
            self.problems_store.append([severity, message, where, target])

    def refresh_problems(self, path: Optional[str] = None) -> None:
        """Diagnostics of the open file (errors, warnings, hints), shown in the Problems tab."""
        if not hasattr(self, "problems_store"):
            return
        path = path or self.area.current_path()
        if not path or not os.path.isfile(path):
            self._set_problems([])
            return
        try:
            with open(path, encoding="utf-8", errors="replace", newline="") as handle:
                text = handle.read()
        except OSError:
            return
        detection = languages.detect(path, self._settings_for(path).custom)
        found = diagnostics.analyze(text, detection, self._settings_for(path))
        rows = [(item.severity, f"{item.message}  [{item.code}]",
                 f"{os.path.relpath(path, self.folder)}:{item.line}:{item.column}", (path, item.line))
                for item in found]
        self._set_problems(rows)
        self._mark_in_editor(path, text, found)
        self.refresh_todo_list()  # a saved file may have changed its TODO words

    def _mark_in_editor(self, path: str, text: str, found) -> None:
        """Error hints in the Howl editor of the file: wavy underlines, the message shows at the line."""
        lines = text.split("\n")
        rows = []
        if SettingsStore(self.folder).value("ogmkdev_diagnostic_marks", path) == "on":
            for item in found:
                kind = _HOWL_KINDS.get(item.severity)
                if kind is None or not 0 < item.line <= len(lines):
                    continue
                line, start, end = diagnostics.hint_place(lines, item.line, item.column)
                rows.append((line, start, end, kind, f"{item.message} [{item.code}]"))
        self.editors.hints(path, rows)
        self.editors.todos(path, self._todo_marks(path, text))  # the TODO words have a source of their own

    def _todo_marks(self, path: str, text: str):
        """The TODO words of the file as hints of kind todo: the Howl editor draws them with a background."""
        keywords = todos.parse_keywords(SettingsStore(self.folder).value("ogmkdev_todo_keywords", path)
                                        or todos.DEFAULT_KEYWORDS)
        return todos.todo_marks(path, text, keywords)

    def _follow_todo_marks(self, info, path) -> None:
        """While the focused file is modified, its TODO words follow the text as it is typed: the text is read from the Howl
        buffer, and the marks are set again only when the text has changed since the last look."""
        if not info or not info.get("modified") or not path:
            return
        text = self.editors.text(path)
        if text is None:
            return
        digests = self.__dict__.setdefault("_todo_digests", {})
        digest = hash(text)
        if digests.get(path) == digest:
            return
        digests[path] = digest
        self.editors.todos(path, self._todo_marks(path, text))

    def _follow_syntax(self, info, path) -> None:
        """The syntax colours of the focused file come from the Python tokenizers (ogmkdev.syntax): the text is read from
        the Howl buffer, and the file is tokenized again only when its text or its mode changed since the last look. The
        colours arrive on the GTK thread (see _syntax_arrived)."""
        if not info or not path:
            self._syntax_seen = None  # a file that is closed is coloured again when it is opened again
            return
        mode = info.get("mode") or ""
        language = syntax_module.language_for(mode, path)
        if language is None:
            return
        text = self.editors.text(path)
        if text is None:
            return
        seen = (path, mode, hash(text))
        if getattr(self, "_syntax_seen", None) == seen:
            return
        self._syntax_seen = seen
        self._syntax_service_for_frame().request(path, mode, language, text)

    def _syntax_service_for_frame(self):
        """The service that tokenizes the files for the Howl editors; it is made when the first file needs it."""
        service = getattr(self, "_syntax_service", None)
        if service is None:
            service = syntax_module.SyntaxService(
                lambda result, error: GLib.idle_add(self._syntax_arrived, result, error))
            self._syntax_service = service
        return service

    def _syntax_arrived(self, result, error) -> bool:
        """Colours that the service computed: they go to the Howl buffers of the file (on the GTK thread)."""
        if error:
            self.set_status(f"syntax colours: {error}")
        elif result:
            self.editors.syntax(result["path"], result["mode"], result["spans"])
        return False  # GLib: run once

    def inspect_folder(self, include_hidden: Optional[bool] = None) -> None:
        """Inspections of the whole project: unused and unresolved imports, missing methods, supertypes. The hidden folders (indexed,
        not shown) are inspected when ``include_hidden`` says so; without an answer the setting ``ogmkdev_inspect_hidden`` does. A
        row of the Problems list opens its file: a file of a hidden folder hangs loose in the tree while it is open."""
        self._ensure_index()
        if include_hidden is None:
            include_hidden = SettingsStore(self.folder).value("ogmkdev_inspect_hidden", os.path.join(self.folder, "_")) == "on"
        found = self.index.inspect(include_hidden=include_hidden)
        rows = [(item.severity, f"{item.message}  [{item.code}]",
                 f"{os.path.relpath(item.file, self.folder)}:{item.line}:{item.column}", (item.file, item.line))
                for item in found]
        self._set_problems(rows)
        self.show_tool("problems")
        self.set_status(f"{len(rows)} inspection(s) in the folder" + (", the hidden folders included" if include_hidden else ""))

    def inspect_with_hidden(self) -> None:
        """Tools > Index > Inspect Project and Hidden Folders: the inspections of the project, the hidden folders too, once."""
        self.inspect_folder(include_hidden=True)

    def _on_problem_activated(self, _view, path, _column) -> None:
        row = self.problems_store[self.problems_store.get_iter(path)]
        target = row[3]
        if isinstance(target, tuple):
            self.open_file(target[0], target[1], 1)

    # ------------------------------------------------------------- index

    def _ensure_index(self) -> None:
        """The index of the workspace is built in the background; until it is ready the index is empty."""
        if getattr(self, "index", None) is None:
            self.index = index_module.ProjectIndex([])
            self._request_index_build("building the index in the background")

    def _request_index_build(self, reason: str) -> None:
        if getattr(self, "_index_builder", None) is None:
            self._index_builder = indexbuild.IndexBuilder(self._deliver_index, self.task_progress)
        self.set_status(reason)
        # what is ignored is not indexed; what is hidden is indexed, but not shown, not searched, not inspected and not watched.
        # The inspections use the settings of the editor.
        self._index_builder.request(self.workspace.folders, _cache_path(self.folder), self.workspace.is_unindexed,
                                    self._settings_for, self.workspace.is_hidden)

    def stop_indexing(self) -> None:
        """Tools > Stop Indexing: ends the index build that runs. The index stays as it was."""
        builder = getattr(self, "_index_builder", None)
        if builder is None or not builder.busy:
            self.set_status("no index build is running")
            return
        builder.cancel()
        self.set_status("index build stopped; the index stays as it was")

    def shutdown_background(self) -> None:
        """The window closes: the index build ends, and no build starts afterwards."""
        builder = getattr(self, "_index_builder", None)
        if builder is not None:
            builder.shutdown()
        syntax_service = getattr(self, "_syntax_service", None)
        if syntax_service is not None:
            syntax_service.shutdown()  # the colours of the Python tokenizers stop with the window
        self.shutdown_tests()  # a test run ends with the window too

    def _deliver_index(self, built, folders, error) -> None:
        """Called on the builder's worker thread: the result is taken over on the GTK main thread."""
        GLib.idle_add(self._index_built, built, folders, error)

    def _index_built(self, built, folders, error) -> bool:
        if built is not None:
            self.index = built
            self._watch_folders(folders)
            self.set_status(f"index ready: {len(built.symbols)} symbols in {len(built.files)} files")
            self.refresh_index_view()
            self.refresh_todo_list()  # the TODO words come with the index: the list follows the build
        else:
            self.set_status(f"index could not be built: {error}")
        return False

    def _watch_folders(self, folders) -> None:
        """Monitors the folders for created, changed, deleted and renamed files; a change starts a rebuild a
        moment later, which the index cache keeps quick."""
        monitors = getattr(self, "_monitors", None)
        if monitors is None:
            monitors = self._monitors = {}
        wanted = set(folders)
        for path in folders:
            if path not in monitors:
                try:
                    monitor = Gio.File.new_for_path(path).monitor_directory(Gio.FileMonitorFlags.NONE, None)
                except GLib.Error:
                    continue
                monitor.connect("changed", self._on_folder_changed)
                monitors[path] = monitor
        for path in [path for path in monitors if path not in wanted]:
            monitors.pop(path).cancel()

    def _on_folder_changed(self, monitor, file, other_file, event) -> None:
        self.follow_disk(file, event)  # the Files tree shows what was created, deleted or moved
        if getattr(self, "_rebuild_source", None):
            GLib.source_remove(self._rebuild_source)
        self._rebuild_source = GLib.timeout_add(700, self._rebuild_after_change)

    # ------------------------------------------------------- index overview

    def _build_index_view(self) -> None:
        """The Index tab of the bottom panel: the index as bars per project folder and per folder below it."""
        self.index_view = IndexView()
        self.add_tool("index", self.index_view)

    def show_index_view(self) -> None:
        """Tools > Show Index Overview: the Index tab, with the numbers of the index as it is now."""
        if not hasattr(self, "index_view"):
            self._build_index_view()
        self.refresh_index_view()
        self.show_tool("index")

    def refresh_index_view(self) -> None:
        if hasattr(self, "index_view"):
            self.index_view.show(overview.folder_counts(self.index, self.project_folders))

    # ------------------------------------------------------- resources

    def _build_resources_view(self) -> None:
        """The Resources tab: memory and threads of the IDE and of the running program, and the size of the index. It is
        refreshed every two seconds while the tab is shown."""
        self.resources_view = ResourcesView()
        self.add_tool("resources", self.resources_view)
        self._resources_source = GLib.timeout_add(2000, self._resources_tick)

    def _resources_tick(self) -> bool:
        if self.tool_on_top("resources"):
            self.refresh_resources_view()
        return True

    def show_resources_view(self) -> None:
        """Tools > Show Resources: the Resources tab, with the numbers as they are now."""
        self.refresh_resources_view()
        self.show_tool("resources")

    def refresh_resources_view(self) -> None:
        program = None
        process = getattr(self, "_process", None)  # the process the Run tab started, while it runs
        if self._service_running():
            found = resources.process_resources(process.pid)
            program = None if isinstance(found, Failure) else found
        own = resources.process_resources(os.getpid())
        index = resources.index_size(self.index, _cache_path(self.folder))
        self.resources_view.show(resources.resource_lines(own, resources.python_threads(), program, index))

    def _rebuild_after_change(self) -> bool:
        self._rebuild_source = None
        self._request_index_build("files changed: updating the index in the background")
        return False

    def refresh_index(self) -> None:
        self._ensure_index()
        self._request_index_build("refreshing the index in the background")

    def clear_index(self) -> None:
        self._remove_index_cache()
        self.index = index_module.ProjectIndex([])
        self._request_index_build("index cleared, rebuilding in the background")

    def _remove_index_cache(self) -> None:
        """Deletes the cached index of the folder; the next build reads every file again."""
        path = _cache_path(self.folder)
        if os.path.isfile(path):
            os.remove(path)

    def _current_class(self) -> Optional[str]:
        path = self.area.current_path()
        if not path:
            return None
        self._ensure_index()
        for symbol in self.index.symbols:
            if symbol.file == path and symbol.kind in ("class", "interface", "trait", "enum"):
                return symbol.name
        return None

    def show_hierarchy(self) -> None:
        """The supertypes and subtypes of the first class in the open file, in the Hierarchy tab."""
        name = self._current_class()
        if not name:
            self.set_status("no class in the open file")
            return
        tree = self.index.hierarchy(name)
        self.hierarchy_store.clear()

        def add(parent, nodes, direction):
            for node in nodes:
                symbol = node.get("symbol")
                label = node.get("name", "")
                where = f"{os.path.relpath(symbol.file, self.folder)}:{symbol.line}" if symbol else ""
                iterator = self.hierarchy_store.append(parent, [label, direction, where,
                                                                (symbol.file, symbol.line) if symbol else None])
                add(iterator, node.get("children", []), direction)

        root = self.hierarchy_store.append(None, [name, "class", "", None])
        add(root, tree.get("up", []), "supertype")
        add(root, tree.get("down", []), "subtype")
        # what the class uses: its supertypes and traits, and the names it refers to; unknown names are external
        section = self.hierarchy_store.append(root, ["dependencies", "", "", None])
        for dependency in self.index.dependencies(name):
            if dependency.lower() == name.lower():
                continue
            found = self.index.find(dependency)
            symbol = found[0] if found else None
            label = dependency if symbol else f"{dependency}  (external)"
            where = f"{os.path.relpath(symbol.file, self.folder)}:{symbol.line}" if symbol else ""
            self.hierarchy_store.append(section, [label, "dependency", where,
                                                  (symbol.file, symbol.line) if symbol else None])
        self.hierarchy_view.expand_all()
        self.class_diagram.show(tree)
        self.show_tool("hierarchy")
        self.set_status(f"hierarchy of {name}")

    def _on_hierarchy_activated(self, _view, path, _column) -> None:
        row = self.hierarchy_store[self.hierarchy_store.get_iter(path)]
        target = row[3]
        if isinstance(target, tuple):
            self.open_file(target[0], target[1], 1)

    def _show_symbols(self, title: str, symbols) -> None:
        self.search_store.clear()
        for symbol in symbols:
            where = f"{os.path.relpath(symbol.file, self.folder)}:{symbol.line}"
            self.search_store.append([where, f"{symbol.kind} {symbol.name}", symbol.file])
        self.show_tool("search")
        self.set_status(f"{len(symbols)} {title}")

    def go_to_definition(self) -> None:
        self._ensure_index()
        self.ask_text("Go to definition", "Name of the class, function or method:", self._definitions_of)

    def _definitions_of(self, name: str) -> None:
        symbols = self.index.definitions(name)
        if len(symbols) == 1:
            self.open_file(symbols[0].file, symbols[0].line, symbols[0].column or 1)
        else:
            self._show_symbols(f"definition(s) of {name}", symbols)

    def find_implementations(self) -> None:
        self._ensure_index()
        name = self._current_class()
        if not name:
            self.ask_text("Find implementations", "Name of the class or interface:", self._implementations_of)
            return
        self._implementations_of(name)

    def find_usages(self) -> None:
        """Edit > Find Usages: every occurrence of a name in the PHP, Python, JavaScript, TypeScript, SQL, markup and style files."""
        self._ensure_index()
        self.ask_text("Find usages", "Name of the variable, function, class or member:", self._usages_of)

    def _usages_of(self, name: str) -> None:
        name = name.strip()
        if not name:
            return
        self._ensure_index()
        hits = self.index.references(name)
        lines_of = {}
        self.search_store.clear()
        for path, line, _column in hits:
            if path not in lines_of:
                lines_of[path] = _read_lines(path)
            lines = lines_of[path]
            text = lines[line - 1].strip() if 0 < line <= len(lines) else ""
            self.search_store.append([f"{os.path.relpath(path, self.folder)}:{line}", text[:200], path])
        self.show_tool("search")
        builder = getattr(self, "_index_builder", None)
        note = " (the index is still being built)" if builder is not None and builder.busy else ""
        self.set_status(f"{len(hits)} usage(s) of {name}{note}")

    def _implementations_of(self, name: str) -> None:
        self._ensure_index()
        self._show_symbols(f"implementation(s) of {name}", self.index.subtypes(name))

    # ---------------------------------------------------------- settings

    def open_global_settings(self) -> None:
        self._settings_window("")

    def open_project_settings(self) -> None:
        """Settings > Project Settings...: opens on File Tree, where the folders of the project are explored and given their roles."""
        self._settings_window("File Tree", scope="project")

    def open_diagnostic_settings(self) -> None:
        self._settings_window("Diagnostics")

    def _settings_window(self, only_group: str, scope: str = "global") -> SettingsDialog:
        """The settings of one scope: global (Preferences) or project (the .editorconfig of the project). The
        category ``only_group`` ("Diagnostics", or "Diagnostics / PHP") is selected when the dialog opens; "" selects
        the first category."""
        dialog = self.track_dialog(
            "settings", "Preferences" if scope == "global" else "Project Settings",
            lambda: SettingsDialog(self, SettingsStore(self.folder), scope, only_group, self._after_settings_saved,
                                   self._choose_folder))
        dialog.present()
        return dialog

    def _follow_folder_settings(self) -> None:
        """The tree shows what the settings say. When the roles, the rules or the ignored folders changed, the workspace is read again
        and the tree, the run list and the index are built from it (a file that is open and no longer shown hangs loose in the tree).
        Settings that did not change the workspace rebuild nothing."""
        settings = SettingsStore(self.folder).effective_for(os.path.join(self.folder, "_"))
        if Workspace.from_properties(self.project_folders, settings) != self.workspace:
            self._reload_project()
            self.set_status("the folders of the project changed: tree and index follow")

    def _after_settings_saved(self, values: Dict[str, str]) -> None:
        """What the frame does once the settings are saved: the open editors, the templates and the problems follow."""
        self._settings_changed()
        self._sync_attached_folders()  # the folders the project settings name are the attached ones
        self._follow_folder_settings()  # the roles and the ignored folders, as the explorer of the project settings sets them
        if not self.mode_pinned:  # the light or dark colours of the setting, unless the start gave a --mode
            mode = appearance_mode(SettingsStore(self.folder))
            if mode != self.mode:
                self.set_theme(mode)
        for open_path in self.editors.files():
            self.publish_templates(open_path)
        self.refresh_problems()
        self.set_status("preferences saved")
