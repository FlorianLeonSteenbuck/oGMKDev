"""The default menus of the frame, as tables, and how they fill the menu kit (``ogmkdev.kit.menus``).

Each entry is (label, action name, accelerator, target): a target is the name of a Frame method, or "howl:<command>" for a
Howl command in the focused editor. A Group is a submenu of its own with entries of its own; None between entries starts a new
section, which the menu draws apart with a separator.

The tables are only the first content of the menu kit: ``fill_menu_bar`` and ``fill_contexts`` put them into the ``MenuBar`` and the
``Contexts`` of the application (``Manage.menus`` and ``Manage.contexts``), and the frame builds its GTK menus from those, so an
entry added there later (``manage.menus.extend("Tools/Navigate", ...)``, then ``frame.rebuild_menus()``) is a menu entry like the
ones below, with an action of its own, an accelerator and a place in Search Everywhere.
"""

from typing import Iterator, NamedTuple, Tuple

from ..kit.menus import Contexts, Menu, MenuBar


class Group(NamedTuple):
    """A submenu: its label in the menu it is in, and its entries (actions, groups, and None for a separator)."""

    label: str
    entries: tuple


MENUS = (
    ("File", (
        ("New Editor", "new-editor", "", "add_editor"),
        ("New File...", "new-file", "", "new_file"),
        ("New Class...", "new-class", "", "new_class"),
        ("Open...", "open", "<Control>o", "open_dialog"),
        ("Open Folder...", "open-folder", "<Control><Shift>o", "open_folder"),
        ("Add Folder to Workspace...", "add-folder", "", "add_folder_to_workspace"),
        ("Import KDevelop Project...", "import-kdevelop", "", "import_kdevelop_project"),
        ("Import KDevelop Sessions", "import-kdevelop-sessions", "", "import_kdevelop_sessions"),
        ("Linked Projects...", "linked-projects", "", "show_linked_projects"),
        ("Import JetBrains Project...", "import-jetbrains", "", "import_jetbrains_project"),
        ("Quick Open...", "quick-open", "<Control>p", "quick_open"),
        ("Save", "save", "<Control>s", "save_current"),
        ("Save As...", "save-as", "<Control><Shift>s", "save_as"),
        ("Rename...", "rename", "F2", "rename_path"),
        ("Move...", "move", "", "move_path"),
        ("Close Tab", "close-tab", "", "close_tab"),
        ("Quit", "quit", "<Control>q", "quit_frame"),
    )),
    ("Edit", (
        ("Undo", "undo", "", "howl:editor-undo"),
        ("Redo", "redo", "", "howl:editor-redo"),
        None,
        Group("Multiple Cursors", (
            ("Select Next Occurrence", "select-next-occurrence", "<Control><Alt>j", "howl:editor-select-next-occurrence"),
            ("Select All Occurrences", "select-all-occurrences", "<Control><Shift><Alt>j",
             "howl:editor-select-all-occurrences"),
            ("Add Caret Above", "add-caret-above", "<Control><Alt>Up", "howl:editor-add-caret-above"),
            ("Add Caret Below", "add-caret-below", "<Control><Alt>Down", "howl:editor-add-caret-below"),
            ("Split Selection into Lines", "split-selection-into-lines", "<Shift><Alt>i",
             "howl:editor-split-selection-into-lines"),
            ("Column Selection Mode", "toggle-column-mode", "", "howl:editor-toggle-column-mode"),
        )),
        None,
        ("Find Usages...", "find-usages", "<Shift>F12", "find_usages"),
        ("Fold or Unfold Block", "toggle-fold", "<Control>period", "howl:fold-toggle"),
        ("Search Everywhere...", "search-everywhere", "<Control><Shift>a", "search_everywhere"),
        None,
        ("Generate Doc Comment", "generate-doc", "<Control><Alt>d", "generate_doc_comment"),
        ("Organize Imports", "organize-imports", "<Control><Alt>o", "organize_imports"),
        None,
        ("Local History", "local-history", "", "show_local_history"),
        ("Extract Patch Set...", "extract-patch-set", "", "extract_patch_set"),
        ("Export History as Patch...", "export-history-patch", "", "export_history_patch"),
    )),
    ("View", (
        ("Split Right", "split-right", "", "split_right"),
        ("Split Down", "split-down", "", "split_down"),
        ("Split into Four", "split-four", "", "split_four"),
        ("Split into Six", "split-six", "", "split_six"),
        ("Close Pane", "close-pane", "", "close_active_pane"),
        ("Restore Panels", "restore-panels", "", "restore_panels"),
    )),
    ("Tools", (
        Group("Navigate", (
            ("Search in Files...", "search-in-files", "<Control><Shift>f", "focus_find"),
            ("Go to Definition...", "go-to-definition", "", "go_to_definition"),
            ("Find Implementations", "find-implementations", "", "find_implementations"),
            ("Show Type Hierarchy", "show-hierarchy", "", "show_hierarchy"),
            ("Show Structure", "show-structure", "<Control><Alt>s", "show_structure"),
            ("Show Preview", "show-preview", "<Control><Alt>p", "show_preview"),
            ("Show TODOs", "show-todos", "<Control><Alt>t", "show_todos"),
            ("Show Current File in Files", "reveal-file", "", "reveal_current_file"),
        )),
        Group("New Component", (
            ("React...", "new-react", "", "new_react_component"),
            ("Vue...", "new-vue", "", "new_vue_component"),
            ("Svelte...", "new-svelte", "", "new_svelte_component"),
            ("Angular...", "new-angular", "", "new_angular_component"),
            ("Lit...", "new-lit", "", "new_lit_component"),
        )),
        Group("Index", (
            ("Inspect Project", "inspect-folder", "", "inspect_folder"),
            ("Inspect Project and Hidden Folders", "inspect-hidden", "", "inspect_with_hidden"),
            ("Refresh Index", "refresh-index", "", "refresh_index"),
            ("Show Index Overview", "show-index-view", "", "show_index_view"),
            ("Stop Indexing", "stop-indexing", "", "stop_indexing"),
            ("Clear Index and Rebuild", "clear-index", "", "clear_index"),
        )),
        Group("Tests", (
            ("Run Tests", "run-tests", "", "run_tests"),
            ("Run Selected Runner", "run-test-runner", "", "run_selected_test_runner"),
            ("Stop Tests", "stop-tests", "", "stop_tests"),
            ("Stop Selected Runner", "stop-test-runner", "", "stop_selected_test_runner"),
            ("Show Tests", "show-tests", "", "show_tests"),
        )),
        Group("Git", (
            ("Show Git Changes", "show-git", "<Control><Alt>g", "show_git"),
            ("Show Changes", "show-changes", "", "show_changes"),
            ("Stage Selected Files", "git-stage", "", "git_stage"),
            ("Unstage Selected Files", "git-unstage", "", "git_unstage"),
            ("Commit Staged...", "git-commit", "", "git_commit"),
        )),
        Group("Staging", (
            ("Show Staging", "show-staging", "", "show_staging_view"),
            ("Refresh Machines", "refresh-staging", "", "refresh_staging"),
            ("Start Selected", "staging-start", "", "staging_start_selected"),
            ("Stop Selected", "staging-stop", "", "staging_stop_selected"),
        )),
        None,
        ("Show Services", "show-services", "", "show_services_view"),
        ("Show Resources", "show-resources", "", "show_resources_view"),
        ("Export Documentation (HTML)...", "export-docs", "", "export_documentation"),
    )),
    ("Settings", (
        ("Preferences...", "preferences", "", "open_global_settings"),
        ("Project Settings...", "project-settings", "", "open_project_settings"),
        ("Error Hinting...", "error-hinting", "", "open_diagnostic_settings"),
    )),
    ("Run", (
        ("Run Configuration", "run-configuration", "", "run_selected"),
        ("Edit Run Configurations...", "edit-run-configurations", "", "edit_run_configurations"),
        ("Debug Configuration", "debug-configuration", "<Shift>F9", "debug_selected"),
        ("Continue", "debug-continue", "F5", "debug_continue"),
        ("Step Over", "step-over", "F8", "step_over"),
        ("Step Into", "step-into", "F7", "step_into"),
        ("Step Out", "step-out", "<Shift>F7", "step_out"),
        ("Stop Debugging", "debug-stop", "<Shift>F5", "stop_debugging"),
        ("Stop Process", "stop-process", "", "stop_process"),
        ("Toggle Breakpoint", "toggle-breakpoint", "F9", "howl:breakpoint-toggle"),
    )),
    ("Help", (
        ("About", "about", "", "show_about"),
    )),
)

# The right-click menu of the editor area, in groups (None separates them). It is a popover of the
# window, so it lies over the Howl editors and the rest of the frame.
CONTEXT_MENU = (
    ("Cut", "ctx-cut", "howl:editor-cut"),
    ("Copy", "ctx-copy", "howl:editor-copy"),
    ("Paste", "ctx-paste", "howl:editor-paste"),
    ("Select All", "ctx-select-all", "howl:editor-select-all"),
    None,
    ("Go to Definition", "ctx-definition", "howl:word-definition"),
    ("Toggle Breakpoint", "ctx-breakpoint", "howl:breakpoint-toggle"),
    ("Fold or Unfold Block", "ctx-fold", "howl:fold-toggle"),
    None,
    ("Show Current File in Files", "ctx-reveal", "reveal_current_file"),
)

# The right-click menu of the Files tree (the row it was opened on is the one that is meant)
TREE_MENU = (
    ("New File...", "tree-new-file", "new_file"),
    ("New Folder...", "tree-new-folder", "new_folder"),
    None,
    ("Rename...", "tree-rename", "rename_path"),
    ("Move...", "tree-move", "move_path"),
    None,
    ("Copy Path", "tree-copy-path", "copy_tree_path"),
)

# Entries that are not wired yet (their status line says so); none at the moment
PENDING: dict = {}


def actions(entries, path: Tuple[str, ...] = ()) -> Iterator[Tuple[Tuple[str, ...], tuple]]:
    """Every action of ``entries`` and of their submenus, as (menu path, action entry). The path names the menus the action
    is in, the title of the menu bar first."""
    for entry in entries:
        if isinstance(entry, Group):
            yield from actions(entry.entries, path + (entry.label,))
        elif entry is not None:
            yield path, entry


def all_actions() -> Iterator[Tuple[Tuple[str, ...], tuple]]:
    """Every action of the menu bar, as (menu path, action entry)."""
    for title, entries in MENUS:
        yield from actions(entries, (title,))


def menu_path(name: str) -> str:
    """The menu path of an action as the hints name it, for example "Tools > Navigate > Show Structure"."""
    for path, (label, action, _accelerator, _target) in all_actions():
        if action == name:
            return " > ".join((*path, label))
    raise KeyError(name)


def _fill(menu: Menu, entries) -> None:
    for entry in entries:
        if entry is None:
            menu.separator()
        elif isinstance(entry, Group):
            _fill(menu.group(entry.label), entry.entries)
        else:
            label, action, accelerator, target = entry
            menu.add(label, action, target, accelerator)


def fill_menu_bar(bar: MenuBar) -> MenuBar:
    """The menus of the table into the menu bar of the application (a menu or an entry that is there already stays)."""
    for title, entries in MENUS:
        _fill(bar.menu(title), entries)
    return bar


def fill_contexts(contexts: Contexts) -> Contexts:
    """The right-click menus of the editor area (``editor``) and of the Files tree (``tree``) into the context menus of the
    application."""
    for name, items in (("editor", CONTEXT_MENU), ("tree", TREE_MENU)):
        menu = contexts.menu(name)
        for item in items:
            if item is None:
                menu.separator()
            else:
                label, action, target = item
                menu.add(label, action, target)
    return contexts
