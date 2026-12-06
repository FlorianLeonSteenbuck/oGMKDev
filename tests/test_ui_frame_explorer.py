"""The explorer of the project settings (ogmkdev/frame/explorer.py): the folders of the project as a tree at the top of File Tree, the
roles and the marks of its rows, the buttons that choose what a folder is, the check mark that shows or ignores it, and what the
choices do to the settings the dialog holds, to the .editorconfig on Save and to the tree of the Files tool afterwards."""

import os
import tempfile
import unittest

from ogmkdev import folderconfig
from ogmkdev.settings import ATTACHED_KEY, SETTINGS_BY_KEY, SettingsStore, folders_text
from ogmkdev.workspace import DEFAULT_EXCLUDES
from tests.frame_support import GTK_AVAILABLE, SKIP_REASON, FrameTestCase, pump_until, walk, write

if GTK_AVAILABLE:
    from gi.repository import Gdk, Gtk

    from ogmkdev.frame import explorer as explorer_module
    from ogmkdev.frame import icons, theme
    from ogmkdev.frame.explorer import EDITABLE, NAME, PATH, ROLE, ROLE_COLOUR, SHOWN, STRIKE, WEIGHT, COLOUR, FolderExplorer
    from ogmkdev.frame.settings_dialog import SettingsDialog

FILES = ("src/app/Shop.php", "src/tests/ShopTest.php", "tests/unit/CartTest.php", "vendor/lib/Lib.php", "web/css/site.css",
         "web/js/app.js", "docs/guide.md", ".hidden/x.txt", "README.md")
DEFAULT_EXCLUDE_TEXT = ",".join(DEFAULT_EXCLUDES)


def colour_of(text):
    colour = Gdk.RGBA()
    colour.parse(text)
    return colour


def put_rows(editor, rows):
    """What a person does to put these rows into a list: removes the rows there are and adds each of the new ones (every step is a
    change of the list, as it is when the buttons are clicked)."""
    for row in list(editor._rows):
        editor.remove(row)
    for text in rows:
        editor.add(text, focus=False)


class RoleCssTests(unittest.TestCase):
    """The CSS of the buttons (pure: it needs no display)."""

    def test_every_role_and_ignored_have_a_colour_for_the_button_and_its_label(self):
        from ogmkdev.frame.theme import ROLE_COLOURS, muted_colour, role_css
        for mode in ("light", "dark"):
            css = "\n".join(role_css(mode))
            for role, colour in ROLE_COLOURS[mode].items():
                with self.subTest(mode=mode, role=role):
                    self.assertIn(f".ogmkdev-roles button.role-{role} label {{ color: {colour}; }}", css)
                    self.assertIn(f"button.role-{role}:checked {{ background-color: alpha({colour}, 0.20); }}", css)
            self.assertIn(muted_colour(mode), css)
            for choice in ("hidden", "ignored"):
                self.assertIn(f".ogmkdev-roles button.role-{choice} label {{ color: {muted_colour(mode)}; }}", css)

    def test_the_frame_css_carries_them(self):
        from ogmkdev.frame.theme import frame_css, role_css
        css = frame_css("light", "blend")
        for rule in role_css("light"):
            self.assertIn(rule, css)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class ExplorerTests(unittest.TestCase):
    """The explorer inside the project settings, on a project folder in a temporary folder."""

    mode = "light"

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self._directory.name), "project")
        for relative in FILES:
            write(self.project, relative, "x\n")
        self.store = SettingsStore(self.project, global_path=os.path.join(self._directory.name, "global", ".editorconfig"))
        self.parent = Gtk.Window()
        self.parent.mode = self.mode
        self.addCleanup(self.parent.destroy)
        self.saved = []

    def tearDown(self):
        self._directory.cleanup()

    def dialog(self, scope="project", select="File Tree"):
        dialog = SettingsDialog(self.parent, self.store, scope, select, self.saved.append)
        self.addCleanup(dialog.destroy)
        return dialog

    def path(self, relative):
        return os.path.join(self.project, relative)

    def explorer(self, dialog=None):
        dialog = dialog or self.dialog()
        return dialog, dialog._explorer

    def cells(self, explorer, relative):
        """The cells of the row of a path, by name; the folders above it are opened."""
        self.assertTrue(explorer.select(self.path(relative)), relative)
        row = explorer.store[explorer.row_of(self.path(relative))]
        return {"name": row[NAME], "role": row[ROLE], "colour": row[COLOUR], "role_colour": row[ROLE_COLOUR], "shown": row[SHOWN],
                "editable": row[EDITABLE], "struck": row[STRIKE], "weight": row[WEIGHT]}

    # ------------------------------------------------------------ where it is

    def test_the_explorer_is_the_top_of_file_tree_in_the_project_settings(self):
        dialog, explorer = self.explorer()
        self.assertIsInstance(explorer, FolderExplorer)
        self.assertIs(explorer.get_parent(), dialog.page)
        self.assertIs(dialog.page.get_first_child().get_next_sibling().get_next_sibling(), explorer,
                      "after the heading and the message, before the settings")
        self.assertIn("ogmkdev_folder_rules", dialog.shown_keys(), "the settings of the folders are below it")

    def test_other_categories_the_search_and_the_global_preferences_do_not_show_it(self):
        dialog, explorer = self.explorer()
        dialog.select_category("Editor / Indentation")
        self.assertIsNone(explorer.get_parent())
        dialog.select_category("File Tree")
        self.assertIs(explorer.get_parent(), dialog.page)
        dialog.search.set_text("folders")
        self.assertTrue(pump_until(lambda: explorer.get_parent() is None, timeout=10), "a search shows settings only")
        self.assertIsNone(self.dialog("global", "File Tree")._explorer, "the global preferences have no project to explore")

    def test_the_sub_categories_of_file_tree_have_their_settings_only(self):
        dialog, explorer = self.explorer()
        dialog.select_category("File Tree / Rules")
        self.assertIsNone(explorer.get_parent())
        self.assertEqual(["ogmkdev_folder_rules"], dialog.shown_keys())

    # ------------------------------------------------------------ the rows

    def test_the_roots_are_the_project_folder_and_the_attached_folders(self):
        other = os.path.join(os.path.dirname(self.project), "other")
        write(other, "lib/A.php", "x\n")
        dialog, explorer = self.explorer()
        self.assertEqual([self.project], [row[PATH] for row in explorer.store])
        dialog._changed(SETTINGS_BY_KEY[ATTACHED_KEY], folders_text(["../other", "../missing"]))
        self.assertEqual([self.project, other], [row[PATH] for row in explorer.store],
                         "a folder that is attached follows at once, one that does not exist is left out")
        dialog._changed(SETTINGS_BY_KEY[ATTACHED_KEY], "")
        self.assertEqual([self.project], [row[PATH] for row in explorer.store])

    def test_the_entries_of_a_folder_are_read_when_it_is_opened(self):
        _dialog, explorer = self.explorer()
        src = explorer.row_of(self.path("src"))
        self.assertEqual([""], [explorer.store[child][PATH] for child in self.children(explorer, src)],
                         "a folder that was never opened stands for its entries")
        self.assertIsNone(explorer.row_of(self.path("src/app")))
        explorer.tree.expand_row(explorer.store.get_path(src), False)
        self.assertEqual(["app", "tests"], [explorer.store[child][NAME] for child in self.children(explorer, src)])
        self.assertTrue(explorer.tree.row_expanded(explorer.store.get_path(src)),
                        "the folder stays open: the row that stood for its entries leaves after they came")

    @staticmethod
    def children(explorer, node):
        child = explorer.store.iter_children(node)
        while child is not None:
            yield child
            child = explorer.store.iter_next(child)

    def test_the_folders_come_first_and_what_starts_with_a_dot_comes_last(self):
        _dialog, explorer = self.explorer()
        root = explorer.store.get_iter_first()
        self.assertEqual(["docs", "src", "tests", "vendor", "web", ".hidden", "README.md"],
                         [explorer.store[child][NAME] for child in self.children(explorer, root)])

    def test_a_folder_has_the_colour_and_the_name_of_its_role(self):
        _dialog, explorer = self.explorer()
        for relative, label, role in (("src", "Source", "source"), ("tests", "Test", "test"), ("src/tests", "Test", "test"),
                                      ("tests/unit", "Test", "test")):
            with self.subTest(relative):
                cells = self.cells(explorer, relative)
                self.assertEqual(label, cells["role"])
                self.assertEqual(theme.role_colour(self.mode, role), cells["colour"], "the colour of the Files tool")
                self.assertEqual(theme.role_colour(self.mode, role), cells["role_colour"])
                self.assertTrue(cells["shown"])
                self.assertEqual(explorer_module.NORMAL, cells["weight"], "the name decides: no rule of its own")

    def test_a_folder_without_a_role_has_none_and_a_file_neither(self):
        _dialog, explorer = self.explorer()
        for relative in ("docs", "web", "README.md", "src/app/Shop.php"):
            with self.subTest(relative):
                cells = self.cells(explorer, relative)
                self.assertEqual("", cells["role"])
                self.assertIsNone(cells["colour"])
                self.assertTrue(cells["shown"])

    def test_what_is_ignored_is_dimmed_struck_through_and_not_shown(self):
        _dialog, explorer = self.explorer()
        cells = self.cells(explorer, "vendor")
        self.assertEqual("Ignored", cells["role"])
        self.assertEqual(theme.muted_colour(self.mode), cells["colour"])
        self.assertTrue(cells["struck"])
        self.assertFalse(cells["shown"])
        self.assertTrue(cells["editable"], "the person can show it")
        below = self.cells(explorer, "vendor/lib/Lib.php")
        self.assertTrue(below["struck"], "everything below an ignored folder is not shown either")

    def test_a_dot_folder_is_not_shown_and_has_nothing_to_choose(self):
        _dialog, explorer = self.explorer()
        cells = self.cells(explorer, ".hidden")
        self.assertEqual("Dot-folder", cells["role"])
        self.assertTrue(cells["struck"])
        self.assertFalse(cells["editable"])
        self.assertEqual("Dot-file", self.cells(explorer, ".hidden/x.txt")["role"])

    def test_a_dot_folder_that_is_ignored_by_name_has_nothing_to_choose_either(self):
        write(self.project, ".git/HEAD", "x\n")
        _dialog, explorer = self.explorer()
        cells = self.cells(explorer, ".git")
        self.assertEqual(("Ignored", False, True), (cells["role"], cells["shown"], cells["struck"]))
        self.assertFalse(cells["editable"], ".git is a dot-folder as well: it is never shown")

    def test_a_rule_of_the_folder_itself_is_bold_and_a_rule_above_is_not(self):
        self.store.write("project", SETTINGS_BY_KEY["ogmkdev_folder_rules"], "web=assets")
        _dialog, explorer = self.explorer()
        self.assertEqual(explorer_module.BOLD, self.cells(explorer, "web")["weight"])
        below = self.cells(explorer, "web/css")
        self.assertEqual("Assets", below["role"])
        self.assertEqual(explorer_module.NORMAL, below["weight"])

    def test_no_role_by_rule_is_said_so(self):
        self.store.write("project", SETTINGS_BY_KEY["ogmkdev_folder_rules"], "tests=none")
        _dialog, explorer = self.explorer()
        cells = self.cells(explorer, "tests")
        self.assertEqual("No role", cells["role"])
        self.assertIsNone(cells["colour"])
        self.assertEqual("", self.cells(explorer, "docs")["role"], "a folder that has none by itself says nothing")

    # ------------------------------------------------------------ the buttons

    def test_the_buttons_follow_the_selected_row(self):
        self.store.write("project", SETTINGS_BY_KEY["ogmkdev_folder_rules"], "web=assets; tests=none")
        _dialog, explorer = self.explorer()
        down = lambda: [choice for choice, button in explorer.buttons.items() if button.get_active()]
        self.assertEqual([], down(), "nothing selected: no choice")
        self.assertTrue(all(not button.get_sensitive() for button in explorer.buttons.values()))
        self.assertEqual(explorer_module.NOTHING_SELECTED, explorer.info.get_text())
        for relative, choice in (("web", "assets"), ("tests", "none"), ("docs", "auto"), ("web/css", "auto"), ("vendor", "ignored")):
            with self.subTest(relative):
                explorer.select(self.path(relative))
                self.assertEqual([choice], down())
                self.assertTrue(explorer.buttons[choice].get_sensitive())

    def test_what_a_row_cannot_take_is_dimmed(self):
        _dialog, explorer = self.explorer()
        sensitive = lambda: sorted(choice for choice, button in explorer.buttons.items() if button.get_sensitive())
        explorer.select(self.path("docs"))
        self.assertEqual(sorted(folderconfig.CHOICES), sensitive())
        explorer.select(self.path("README.md"))
        self.assertEqual(["auto", "ignored"], sensitive(), "a file has no role: it is shown or ignored")
        explorer.select(self.path(".hidden"))
        self.assertEqual([], sensitive(), "a dot-folder is never shown")
        explorer.select(self.project)
        self.assertEqual([], sensitive(), "the project folder has no role of its own")

    def test_the_line_under_the_buttons_says_what_decides(self):
        self.store.write("project", SETTINGS_BY_KEY["ogmkdev_folder_rules"], "web=assets")
        _dialog, explorer = self.explorer()
        explorer.select(self.path("web/css"))
        self.assertEqual("web/css: assets, shown; rule 'web=assets', which applies to everything below web", explorer.info.get_text())
        explorer.select(self.path("src"))
        self.assertEqual("src: source, shown; its name 'src' makes it a source folder", explorer.info.get_text())
        explorer.select(self.path("vendor"))
        self.assertEqual("vendor: not shown, ignored by 'vendor'", explorer.info.get_text())

    # ------------------------------------------------------------ the choices

    def test_a_button_writes_the_rule_of_the_folder_and_the_tree_follows(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web/css"))
        explorer.buttons["assets"].set_active(True)  # the click
        self.assertEqual("web/css=assets", dialog.values()["ogmkdev_folder_rules"])
        self.assertEqual("web/css: assets, shown; rule 'web/css=assets'", explorer.info.get_text())
        self.assertTrue(explorer.buttons["assets"].get_active())
        cells = self.cells(explorer, "web/css")
        self.assertEqual(("Assets", theme.role_colour(self.mode, "assets")), (cells["role"], cells["colour"]))
        self.assertEqual(explorer_module.BOLD, cells["weight"])
        self.assertEqual("", self.cells(explorer, "web")["role"], "the folder above has no role")

    def test_a_role_goes_to_everything_below_and_the_list_of_rules_shows_the_rule(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("build")
        for relative in ("web", "web/css", "web/js"):
            self.assertEqual("Build", self.cells(explorer, relative)["role"], relative)
        rules = dialog._rows["ogmkdev_folder_rules"][1]
        self.assertEqual(["web=build"], rules.rows(), "the list of rules on the page shows what the explorer wrote")
        self.assertTrue(dialog._rows["ogmkdev_folder_rules"][2].get_sensitive(), "and it can be reset")

    def test_choosing_again_replaces_the_rule_and_automatic_drops_it(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("test")
        explorer.choose("source")
        self.assertEqual("web=source", dialog.values()["ogmkdev_folder_rules"])
        explorer.choose("auto")
        self.assertEqual("", dialog.values()["ogmkdev_folder_rules"])
        self.assertEqual("", self.cells(explorer, "web")["role"])

    def test_no_role_takes_the_role_from_a_test_folder_and_from_what_is_below_it(self):
        _dialog, explorer = self.explorer()
        explorer.select(self.path("tests"))
        explorer.choose("none")
        self.assertEqual("No role", self.cells(explorer, "tests")["role"])
        below = self.cells(explorer, "tests/unit")
        self.assertEqual(("", None), (below["role"], below["colour"]), "no role below it either, and nothing to say about it")

    def test_a_choice_that_changes_nothing_writes_nothing(self):
        dialog, explorer = self.explorer()
        before = dialog.values()
        explorer.select(self.path("docs"))
        change = explorer.choose("auto")
        self.assertEqual({}, change.values)
        self.assertEqual(before, dialog.values())

    def test_ignored_adds_the_folder_to_the_ignored_folders(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web/css"))
        explorer.choose("ignored")
        self.assertEqual(DEFAULT_EXCLUDE_TEXT + ",web/css", dialog.values()["ogmkdev_exclude"])
        self.assertEqual(DEFAULT_EXCLUDE_TEXT.split(",") + ["web/css"], dialog._rows["ogmkdev_exclude"][1].rows())
        cells = self.cells(explorer, "web/css")
        self.assertEqual(("Ignored", True, False), (cells["role"], cells["struck"], cells["shown"]))
        self.assertTrue(self.cells(explorer, "web/css/site.css")["struck"])
        self.assertFalse(self.cells(explorer, "web/js")["struck"], "its neighbour is not ignored")

    def test_the_check_mark_shows_and_ignores_and_keeps_the_role(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("assets")
        change = explorer.toggle_shown(self.path("web"))
        self.assertEqual({"ogmkdev_exclude": DEFAULT_EXCLUDE_TEXT + ",web"}, change.values)
        self.assertEqual("web=assets", dialog.values()["ogmkdev_folder_rules"], "the role is kept while it is ignored")
        self.assertEqual("Ignored", self.cells(explorer, "web")["role"])
        explorer.toggle_shown(self.path("web"))
        self.assertEqual(DEFAULT_EXCLUDE_TEXT, dialog.values()["ogmkdev_exclude"])
        cells = self.cells(explorer, "web")
        self.assertEqual(("Assets", True), (cells["role"], cells["shown"]), "shown again, as it was")

    def test_the_check_mark_in_the_tree_is_the_same_as_the_call(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("vendor"))
        path = explorer.store.get_path(explorer.row_of(self.path("vendor")))
        explorer._on_shown_toggled(None, path.to_string())  # a click on the check mark
        self.assertNotIn("vendor", dialog.values()["ogmkdev_exclude"].split(","))
        self.assertEqual(self.path("vendor"), explorer.selected_path(), "the row is selected by the click")

    def test_showing_what_a_name_hid_says_what_else_that_shows(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("vendor"))
        change = explorer.choose("source")
        self.assertEqual(1, len(change.notes))
        self.assertIn("'vendor' is no longer ignored", explorer.notes.get_text())
        self.assertIn("not only this one", explorer.notes.get_text())
        self.assertEqual("source", folderconfig_role(dialog, self.path("vendor")))
        explorer.select(self.path("docs"))
        self.assertEqual("", explorer.notes.get_text(), "the notes are about the row they were made on")

    # ------------------------------------------------------------ hidden, but indexed

    def test_there_is_a_button_for_hidden_between_the_roles_and_ignored(self):
        _dialog, explorer = self.explorer()
        self.assertEqual(list(folderconfig.CHOICES), list(explorer.buttons))
        self.assertEqual(["hidden", "ignored"], list(explorer.buttons)[-2:])
        self.assertEqual("Hidden", explorer.buttons["hidden"].get_label())
        self.assertIn("indexed", explorer.buttons["hidden"].get_tooltip_text())
        self.assertIn("not indexed", explorer.buttons["ignored"].get_tooltip_text())

    def test_hidden_moves_vendor_from_the_ignored_to_the_hidden_folders_and_the_row_says_so(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("vendor"))
        self.assertTrue(explorer.buttons["ignored"].get_active())
        change = explorer.choose("hidden")
        self.assertEqual("vendor", dialog.values()["ogmkdev_hide"])
        self.assertNotIn("vendor", dialog.values()["ogmkdev_exclude"].split(","))
        self.assertEqual(["vendor"], dialog._rows["ogmkdev_hide"][1].rows(), "the list of the page follows")
        self.assertNotIn("vendor", dialog._rows["ogmkdev_exclude"][1].rows())
        self.assertTrue(explorer.buttons["hidden"].get_active())
        self.assertIn("hidden by 'vendor', but indexed", explorer.info.get_text())
        self.assertIn("'vendor' is now hidden instead of ignored", explorer.notes.get_text())
        self.assertIn("not only this one", explorer.notes.get_text())
        self.assertEqual("vendor", change.values["ogmkdev_hide"])
        cells = self.cells(explorer, "vendor")
        self.assertEqual(("Hidden, indexed", False, False, theme.muted_colour(self.mode)),
                         (cells["role"], cells["shown"], cells["struck"], cells["colour"]),
                         "dimmed like what is ignored, but not struck through: it is in the index")
        self.assertEqual("Hidden, indexed", self.cells(explorer, "vendor/lib/Lib.php")["role"], "and so is everything below it")

    def test_the_check_mark_shows_what_is_hidden(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("docs"))
        explorer.choose("hidden")
        self.assertEqual("docs", dialog.values()["ogmkdev_hide"])
        explorer.toggle_shown(self.path("docs"))
        self.assertEqual("", dialog.values()["ogmkdev_hide"])
        cells = self.cells(explorer, "docs")
        self.assertEqual(("", True), (cells["role"], cells["shown"]))
        explorer.toggle_shown(self.path("docs"))  # a shown row is ignored, as before
        self.assertIn("docs", dialog.values()["ogmkdev_exclude"].split(","))
        self.assertEqual("", dialog.values()["ogmkdev_hide"])

    def test_hiding_a_folder_that_has_a_role_keeps_the_role_for_when_it_is_shown_again(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("assets")
        explorer.choose("hidden")
        self.assertEqual("web=assets", dialog.values()["ogmkdev_folder_rules"], "the rule stays while it is hidden")
        self.assertEqual("Hidden, indexed", self.cells(explorer, "web")["role"])
        explorer.toggle_shown(self.path("web"))
        self.assertEqual("Assets", self.cells(explorer, "web")["role"], "shown again, as it was")

    def test_a_file_can_be_hidden(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("README.md"))
        explorer.choose("hidden")
        self.assertEqual("README.md", dialog.values()["ogmkdev_hide"])
        self.assertEqual("Hidden, indexed", self.cells(explorer, "README.md")["role"])

    def test_a_file_can_be_ignored_but_has_no_role(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("README.md"))
        change = explorer.choose("source")
        self.assertEqual({}, change.values)
        self.assertIn("a file has no role", explorer.notes.get_text())
        explorer.choose("ignored")
        self.assertIn("README.md", dialog.values()["ogmkdev_exclude"].split(","))

    def test_a_dot_folder_and_the_project_folder_change_nothing(self):
        dialog, explorer = self.explorer()
        before = dialog.values()
        for relative in (".hidden", ""):
            explorer.select(self.path(relative) if relative else self.project)
            for choice in folderconfig.CHOICES:
                explorer.choose(choice)
        self.assertEqual(before, dialog.values())

    # ------------------------------------------------------------ the settings the explorer reads

    def test_editing_the_rows_of_a_list_changes_the_tree(self):
        dialog, explorer = self.explorer()
        self.assertEqual("Ignored", self.cells(explorer, "vendor")["role"])
        put_rows(dialog._rows["ogmkdev_exclude"][1], ["docs"])
        self.assertEqual("", self.cells(explorer, "vendor")["role"], "vendor is no longer ignored")
        self.assertEqual("Ignored", self.cells(explorer, "docs")["role"])
        put_rows(dialog._rows["ogmkdev_test_roots"][1], ["web"])
        self.assertEqual("Test", self.cells(explorer, "web/css")["role"], "the name web is a test folder now")
        self.assertEqual("", self.cells(explorer, "tests")["role"], "and tests is not")

    def test_a_reset_puts_the_explorer_back(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("assets")
        dialog._reset("ogmkdev_folder_rules")
        self.assertEqual("", self.cells(explorer, "web")["role"])
        self.assertIs(explorer.get_parent(), dialog.page, "the page is built again with the explorer in it")

    def test_the_explorer_keeps_its_rows_open_while_the_settings_change(self):
        _dialog, explorer = self.explorer()
        explorer.select(self.path("src/app/Shop.php"))
        explorer.choose("auto")
        self.assertTrue(explorer.tree.row_expanded(explorer.store.get_path(explorer.row_of(self.path("src/app")))))
        explorer.select(self.path("src"))
        explorer.choose("build")
        self.assertTrue(explorer.tree.row_expanded(explorer.store.get_path(explorer.row_of(self.path("src")))))
        self.assertEqual("Build", self.cells(explorer, "src/app")["role"])

    # ------------------------------------------------------------ saving

    def test_save_writes_the_rules_and_the_ignored_folders_to_the_editorconfig(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("assets")
        explorer.select(self.path("docs"))
        explorer.choose("ignored")
        self.assertFalse(os.path.exists(os.path.join(self.project, ".editorconfig")), "nothing is written before Save")
        dialog.save()
        with open(os.path.join(self.project, ".editorconfig"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("ogmkdev_folder_rules = web=assets", text)
        self.assertIn("ogmkdev_exclude = " + DEFAULT_EXCLUDE_TEXT + ",docs", text)
        self.assertEqual("web=assets", self.store.value("ogmkdev_folder_rules", self.path("_")), "the project's file, read back")

    def test_cancel_writes_nothing(self):
        dialog, explorer = self.explorer()
        explorer.select(self.path("web"))
        explorer.choose("assets")
        dialog.destroy()
        self.assertFalse(os.path.exists(os.path.join(self.project, ".editorconfig")))


class DarkExplorerTests(ExplorerTests):
    """The same explorer in dark mode takes the colours of the dark palette."""

    mode = "dark"

    def test_the_colours_are_not_those_of_the_light_palette(self):
        _dialog, explorer = self.explorer()
        explorer.select(self.path("src"))
        row = explorer.store[explorer.row_of(self.path("src"))]
        self.assertEqual(theme.role_colour("dark", "source"), row[COLOUR])
        self.assertNotEqual(theme.role_colour("light", "source"), row[COLOUR])
        explorer.select(self.path("vendor"))
        self.assertEqual(theme.muted_colour("dark"), explorer.store[explorer.row_of(self.path("vendor"))][COLOUR])



def folderconfig_role(dialog, path):
    """The role the workspace of the texts the dialog holds gives a path."""
    from ogmkdev.workspace import Workspace
    return Workspace.from_properties([dialog.store.project_dir], dialog._folder_texts()).role(path)


@unittest.skipUnless(GTK_AVAILABLE, SKIP_REASON)
class FrameExplorerTests(FrameTestCase):
    """The explorer in the frame: the project settings open on it, its buttons have the colours of the roles, and a saved choice changes
    the tree of the Files tool."""

    def setUp(self):
        super().setUp()
        for relative in FILES:
            write(self.folder, relative, "x\n")

    def open_settings(self, frame):
        dialog = frame._settings_window("File Tree", scope="project")
        self.addCleanup(dialog.destroy)
        return dialog, dialog._explorer

    def tree_row(self, frame, name):
        """The row of the Files tool with this name: one of the top, or one directly below the project folder."""
        root = frame.tree_store.get_iter_first()
        for parent in (None, root):
            child = frame.tree_store.iter_children(parent)
            while child is not None:
                if frame.tree_store[child][0] == name:
                    return frame.tree_store[child]
                child = frame.tree_store.iter_next(child)
        return None

    def test_the_project_settings_open_on_file_tree(self):
        frame = self.frame()
        frame.open_project_settings()
        dialog = next(window for window in Gtk.Window.get_toplevels()
                      if isinstance(window, Gtk.Window) and window.get_title() == "Project Settings")
        self.addCleanup(dialog.destroy)
        self.assertEqual("File Tree", dialog._category)
        self.assertIs(dialog._explorer.get_parent(), dialog.page)

    def test_the_explorer_takes_the_mode_of_the_frame(self):
        frame = self.frame(mode="dark")
        _dialog, explorer = self.open_settings(frame)
        self.assertEqual("dark", explorer.mode)
        explorer.select(os.path.join(self.folder, "src"))
        self.assertEqual(theme.role_colour("dark", "source"),
                         explorer.store[explorer.row_of(os.path.join(self.folder, "src"))][COLOUR])

    def test_the_buttons_have_the_colours_of_the_roles(self):
        frame = self.frame()
        _dialog, explorer = self.open_settings(frame)
        pump_until(lambda: False, timeout=0.5)
        for role in ("source", "test", "build", "artifacts", "assets"):
            label = next(widget for widget in walk(explorer.buttons[role]) if isinstance(widget, Gtk.Label))
            wanted, got = colour_of(theme.role_colour("light", role)), label.get_color()
            with self.subTest(role):
                self.assertAlmostEqual(wanted.red, got.red, places=2)
                self.assertAlmostEqual(wanted.green, got.green, places=2)
                self.assertAlmostEqual(wanted.blue, got.blue, places=2)

    def test_a_saved_choice_changes_the_files_tool(self):
        frame = self.frame()
        folder = frame.folder
        self.assertEqual(None, self.tree_row(frame, "web")[3], "web has no colour")
        self.assertIsNotNone(self.tree_row(frame, "docs"))
        dialog, explorer = self.open_settings(frame)
        explorer.select(os.path.join(folder, "web"))
        explorer.choose("assets")
        explorer.select(os.path.join(folder, "docs"))
        explorer.choose("ignored")
        self.assertEqual(None, self.tree_row(frame, "web")[3], "the Files tool follows on Save, not before")
        dialog.save()
        self.assertEqual(theme.role_colour("light", "assets"), self.tree_row(frame, "web")[3])
        self.assertIsNone(self.tree_row(frame, "docs"), "an ignored folder is not in the tree")
        self.assertTrue(frame.workspace.is_hidden(os.path.join(folder, "docs")))
        self.assertEqual("assets", frame.workspace.role(os.path.join(folder, "web/css")))

    def test_a_saved_setting_that_is_no_folder_setting_leaves_the_tree_alone(self):
        frame = self.frame()
        rebuilt = []
        original = frame._reload_project
        frame._reload_project = lambda: (rebuilt.append(1), original())
        dialog, _explorer = self.open_settings(frame)
        dialog._changed(SETTINGS_BY_KEY["tab_width"], "8")
        dialog.save()
        self.assertEqual([], rebuilt, "the tree and the index are not built again for a tab width")
        dialog2, explorer = self.open_settings(frame)
        explorer.select(os.path.join(frame.folder, "web"))
        explorer.choose("build")
        dialog2.save()
        self.assertEqual([1], rebuilt, "but they are for a role")

    def test_a_saved_hidden_folder_leaves_the_tree_but_stays_in_the_index(self):
        write(self.folder, "src/app/Cart.php", "<?php\nnamespace App;\nclass Cart extends \\Lib\\Base {}\n")
        write(self.folder, "vendor/lib/Base.php", "<?php\nnamespace Lib;\nabstract class Base {}\n")
        frame = self.frame()
        self.assertIsNotNone(self.tree_row(frame, "docs"))
        dialog, explorer = self.open_settings(frame)
        explorer.select(os.path.join(frame.folder, "vendor"))
        explorer.choose("hidden")
        explorer.select(os.path.join(frame.folder, "docs"))
        explorer.choose("hidden")
        dialog.save()
        self.assertIsNone(self.tree_row(frame, "docs"), "a hidden folder is not in the tree")
        self.assertIsNone(self.tree_row(frame, "vendor"))
        self.assertTrue(frame.workspace.is_hidden(os.path.join(frame.folder, "docs")))
        self.assertFalse(frame.workspace.is_unindexed(os.path.join(frame.folder, "vendor")))
        self.wait_for_index(frame, "Lib\\Base")  # vendor was ignored by its name before: now it is read
        self.assertTrue(frame.index.is_hidden(os.path.join(frame.folder, "vendor/lib/Base.php")))

    def test_an_open_file_that_is_ignored_hangs_loose_in_the_tree(self):
        frame = self.frame([os.path.join(self.folder, "docs/guide.md")])
        dialog, explorer = self.open_settings(frame)
        explorer.select(os.path.join(frame.folder, "docs"))
        explorer.choose("ignored")
        dialog.save()
        self.assertTrue(pump_until(lambda: self.tree_row(frame, "Loose files") is not None, timeout=10),
                        "the file stays open, below Loose files")


if __name__ == "__main__":
    unittest.main()
