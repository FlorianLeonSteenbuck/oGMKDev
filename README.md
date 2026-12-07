# ogmkdev

## The frame (GTK 4) with the Howl editor

`python3 -m ogmkdev.frame --folder samples/shop [--mode dark --scheme classic] [FILE ...]`

The frame is a GTK 4 window. Its editor areas hold Howl editors: Howl is built as `libhowl.so`
(`packaging/build-howl.sh`) and loaded into the frame's process, so the editor is a GTK widget of the
frame's layout, not a separate window. Details: `howl/OGMKDEV.md`.

- Editor area with panes: split right, down, into four and six; every tab is one Howl editor.
- Howl shows only the editing surface and the cursor position; the colours come from the palettes in
  `ogmkdev/theme.py` (`--mode`, `--scheme`).
- Left: Files, Run configurations, Hierarchy (index), History (local history, patch sets, revert),
  Git (stage, unstage, diff, commit).
- Tool panels: every tool (Files, Run, Hierarchy, Structure, History, Git, Console, Tests, Variables, Problems, Search, TODO,
  Changes, Preview, Index, Resources, Services) is a widget of the layout (`ogmkdev/manage/widgets.py`) and sits on one of three sides:
  left, bottom or right. Drag a tab to another side, to another place of its side, or out of the frame into a window of its own.
  While a tab is dragged, a side that has no tab bar to drop it on (it is empty or closed) shows a **drop strip** at its edge of the
  frame ("Drop here, Right panel"), so the empty right side is a visible target; a tab dropped on the page of an open side goes
  to the end of that side. Closing a tool window gives its tabs back to the sides they came from, in their places.
  Tools can be hidden and shown again without losing their places: right-click a tab (Hide, Move to the ... Panel, Open in a
  Window), or View > Tool Windows (a check item for every tool), and View > Panels closes and opens a whole side. The layout
  (sides, places, hidden tools, closed sides, the tab on top) is kept between sessions in the user's configuration folder
  (`ui/global`). Editor tabs move between panes. View > Restore Panels puts every tool back to its default side and place, shows
  all of them, closes the tool windows and returns the dividers to their default positions.
- Bottom: Console (run output), Watches, Problems (diagnostics of the open file, inspections of the
  folder), Search (search in files), Tests (unit tests of the project, see Run and test), TODO (TODO words in comments with priorities; in the editor each keyword has its own style, set under Settings > Colors > TODO; the list follows saves and index builds), Preview (Markdown, BareDown
  and image files, see below).
- Tools: go to definition, find implementations, show type hierarchy, inspect project, refresh and clear
  the index; Search Everywhere and Quick Open.
- Settings > Preferences edits the global settings; the frame is a single window per session: starting it
  again with files hands them to the running frame.
- Windows and dialogs are the facades of `ogmkdev/manage/` (`Manage.windows`, `Manage.dialogs`); GTK is only their adapter, in
  `ogmkdev/frame/adapters.py`. The frame is the main window of the windows facade and comes up at the size it had when it was
  closed (maximized or not); the windows of tools that a tab is dragged out into do the same (`tools-1`, `tools-2` ...). The
  settings, the run configurations, the linked projects, the about box and the search are dialog windows of the facade: while one is
  open, `windows.modal()` says so, and the toasts stay away. Every question of the frame (a yes or no, a line of text, a
  choice, a folder, a file to open or to save) is a request of the dialogs facade (`ogmkdev/kit/dialogs.py`): `GtkDialogs` shows
  it (an alert, a small window with the check of the answer under the entry, the chooser of the system), and a test swaps in a
  `Scripted` backend that answers. A line of text is no answer when it is empty, unless the question takes it (`empty=True`: the
  namespace and the imports of New Class, where "empty" means "from the folder" and "none").

Screenshots (sample data in `samples/shop`):

![Split panes with Howl editors and the frame's file tree](samples/shop/screenshots/split-panes.png)

![Problems panel with the diagnostics of the sample project](samples/shop/screenshots/problems.png)

![The folders of the project in Settings > Project Settings... > File Tree: roles by colour, ignored folders struck through, the folder lists as rows](samples/shop/screenshots/project-folders.png)

![The controls of the settings dialog: rows with a role and buttons that move them, buttons side by side, switches, the preview of a TODO style](samples/shop/screenshots/settings-controls.png)

Open items are listed at the end of this file.


A lightweight code editor written in Python with GTK 4 (PyGObject), with the Howl editor embedded.
The window follows the layout of KDevelop: menu bar, icon toolbar, tool panels around a tabbed
editor, and a status bar. The product is the editor; its base is the KDevelop source tree in
`kdevelop/`, which is rewritten into Python module by module, plus the Python modules in `ogmkdev/`.

Pure source: no build system beyond `pyproject.toml`, no service, no plugin host, no external
grammar or language server. Every language here is implemented in this repository.

## The editor

- Menu bar (File, Edit, View, Tools, Settings, Run, Help) and icon toolbar. The tables `MENUS` and `CONTEXT_MENU`
  (`ogmkdev/frame/menus.py`) are only the first content of the menu kit (`ogmkdev/kit/menus.py`, held by `Manage.menus` and
  `Manage.contexts`); the frame builds its GTK menus, the actions with their accelerators and the right-click menu of the
  editor from that kit, so an entry added to the kit is a menu entry like the others (see *Extending the menus*). The toolbar is
  the table `TOOLBAR` (`ogmkdev/frame/window.py`). The Tools menu groups its entries in submenus: Navigate, New Component,
  Index, Tests, Git and Staging; Edit has the submenu Multiple Cursors.
- **Icons** come from a theme of our own, `ogmkdev/icons/ogmkdev`, and never from the icon theme of the system, so the frame looks
  the same on every desktop and platform. They are flat symbolic SVGs: GTK paints a symbolic icon in the colour of its widget, so
  one file is dark on the light palette and light on the dark one. The toolbar gives an icon the colour of its role, taken from the
  palette (`tone_colours` in `ogmkdev/frame/theme.py`): run is the green of the test folders, the breakpoint and Stop are red, the
  debugger steps are the blue of the source folders, the inspection is amber. The theme also draws the icons GTK asks for in its own
  widgets (the arrows of submenus, tabs and tree, check marks, the magnifier of the search field), so no other theme is consulted.
  The files are drawn by `tools/make_icons.py` (flat shapes from points, no strokes, because GTK colours only fills); to add an
  icon, add it there, run `python3 tools/make_icons.py`, and use its name. `tests/test_ui_frame_icons.py` fails for an icon name the
  code uses that the theme does not draw, and compares the files with what the script draws.
- **The look is flat** (`css()` in `ogmkdev/theme.py`, plus `frame_css` in `ogmkdev/frame/theme.py`): no bevels and no heavy borders
  (at most two pixels, and only where a thing needs it). A button, a tab or a menu entry has no frame until the pointer is on it; a
  hairline in the border colour divides the parts; the corners are rounded a little. The state of a widget is a tint, so the same
  rules fit the light and the dark palette: a tint of the text colour for hover and pressed, a tint of the accent for the selected
  menu entry, the open menu and the field that has the focus, a line of the accent under the tab that is shown, and the accent for a
  check mark that is on, a progress bar and the focus of a spin button or an entry. Colours only come from the palette. The frame
  has the font of the desktop; Howl's editor font stays on Howl's own widgets (the text, the gutter, the indicators of the footer)
  and on its popups (`.content-box` and `popover:not(.menu)` in `howl/lib/howl/ui/theme.moon`), and never on the whole window.
  A tab is at least 30 pixels high and the tab bar starts a few pixels under the divider above it: the handle of a divider reaches
  into the first pixels below it, and a press there would drag the divider instead of the tab.
  `tests/test_ui_frame_look.py` reads the CSS and looks at the pixels GTK really draws.
- **The look does not depend on the theme of the system.** The frame paints its menu bar, popups, dialogs and window controls from
  its own palette, and takes back what a GTK theme could add to them, because a theme's `background-image`, border, shadow, outline
  and `opacity` are not covered by a `background-color`: the menu bar is a flat strip (not the dark pill a dark theme makes of it),
  a popup menu is its `contents` node only (the `popover` node around it is clear, so the rounded corners show no square and no
  dark frame, and it has a hairline in the border colour and a light shadow), the controls of a window (the cross of the About
  dialog) are a plain glyph in the colour of the chrome, and the separators, the frames of the tabs, the arrows of a tab bar, the
  magnifier of a search field and the focus ring of a field are drawn from the palette as well. Howl's theme (loaded at a higher
  priority than the frame's) paints the editor only: it has no rule on the whole `window`, which covered the chrome of every dialog.
  `tests/test_ui_frame_systheme.py` loads a hostile theme at the priority of a theme (an image on the menu bar, frames and heavy
  shadows on the popups, coloured dots as window controls with the glyph hidden) and compares the frame, and a dialog, under the
  light and the dark variant of the theme of the system (they must not differ outside the editor's text). The About dialog shows the
  logo from the icon theme when the program is installed, and `packaging/logo.svg` when it runs from a checkout.
  Screenshots: `samples/shop/screenshots/menus.png` and `menus-dark.png` (the Edit menu open), `about.png` and `about-dark.png`.
- Left panel: project files (lazy tree), run configurations, hierarchy, structure, history and Git.
  Bottom panel: console, tests, variables and watches, problems, search, TODO, changes, preview, index and resources.
  Right panel: empty until a tab is dragged there (or moved there with the tab menu).
- Editors in panes; the status line shows the cursor, the mode, and whether the file is modified, and with several
  carets how many there are (`3 carets`) and whether column mode is on (`column mode`).
- **Cursor shape**: Settings > Editor > Cursor sets the shape of the cursor and of the extra carets of a multiple selection to a
  line (the default), a block (the letter under it in the colour of the background) or an underline
  (`ogmkdev_cursor_style = line | block | underline`), and whether it blinks (`ogmkdev_cursor_blink = on | off`). An editor without
  the focus keeps the shape and dims it (the block becomes its outline), so it never shows another kind of cursor than the chosen
  one. The colours come from the palette of light and dark mode (`cursor_flairs` in `ogmkdev/frame/theme.py`).
- EditorConfig applied on open and on save: indent, tab width, line endings, charset, trailing whitespace,
  final newline. A saved file that differs from its EditorConfig is written again, and the editor reloads
  it. Scoping keys: `ogmkdev_language`, `ogmkdev_dialect`.
- **Change marks**: since the file was last saved, a stripe in the gutter marks an added line (green by default),
  a changed line (blue) or a removed block (a red triangle); `ogmkdev_change_marks = off` removes them. The colours
  follow `ogmkdev_change_color_added`, `ogmkdev_change_color_modified` and `ogmkdev_change_color_deleted`
  (`#RRGGBB`). The Changes tab of the bottom panel (Tools > Git > Show Changes) shows the unified diff of the focused file.
- BareDown (`.bd`) is highlighted by the `baredown` mode of Howl (`howl/bundles/baredown`): the line kinds
  and the inline spans of `ogmkdev/baredown.py`, with the same rules and the theme's colours.
- Language detection with compound extensions (`page.mustache.html`, `schema.mysql.sql`),
  shebang lines and EditorConfig overrides.
- Diagnostics: the Problems tab lists them with their messages, and Howl shows each message at its line
  (`ogmkdev_diagnostic_marks = off` removes the hints).
- A PHP heredoc or nowdoc named for a language (`<<<SQL`, `<<<HTML`, `<<<JS` ...) is a text of that language, with its colours,
  completion, comment syntax, code templates, diagnostics and clickable references (see *Languages inside languages*).
- Variable-based code templates with Ctrl+Space: a popup lists the templates whose trigger begins with the word before the
  cursor, built in or from EditorConfig, beside a big box with the whole text of the selected one (its places outlined, a bar
  where the cursor will go). Tab puts it in and goes on from place to place; places of the same name are edited together,
  each with a caret of its own. A word without a template gets Howl's completion.
- Breakpoints (F9) in the gutter, run configurations, and GDB (GDB/MI) and XDebug (DBGp)
  debugging: continue, step over, step into, step out, stop, watch expressions, current-line marker.
- Find next, undo and redo.
- Light and dark mode: the setting Light or dark colours (Preferences) sets it when the frame starts and when
  the preferences are saved; View > Dark Theme switches it while the frame runs, and `--mode` overrides it. Three
  colour schemes: `blend` (dark-grey IDE structure with Eclipse's purple accent, the default), `classic`
  and `eclipse` (View > Color scheme, or `--scheme NAME`). All colours are checked for WCAG contrast in
  the tests.

## Keys

| Key | Action |
|---|---|
| Ctrl+N / Ctrl+O / Ctrl+S / Ctrl+W | new / open / save / close tab |
| F2 | rename the clicked or selected file or folder, else the open file (File > Rename...; File > Move... has no key) |
| Ctrl+Shift+F | search in files: the field under the editors (Enter runs the search). The editors have no search or command bar of their own |
| Ctrl+click, middle click | on what is underlined under the mouse: go to it, or open it beside (see "The mouse in the editors") |
| Ctrl+Space | the code templates of the word before the cursor, with the whole text of the selected one (Up / Down choose, Tab, Enter or Ctrl+Space put it in); otherwise Howl's completion |
| Tab / Shift+Tab, Escape | in a template that was put in: the next / previous place, and end the places where the cursor is |
| Ctrl+Z / Ctrl+Shift+Z | undo / redo |
| Alt+click, Ctrl+Shift+click | put an extra caret where the mouse is, or take it away |
| Ctrl+Alt+Up / Ctrl+Alt+Down | add a caret above the topmost / below the bottommost caret |
| Shift+Alt+I | split the selection into one caret at the end of each of its lines (select all, then this: a caret on every line) |
| Shift+F9 | debug the selected run configuration (a native program with GDB, a PHP script with XDebug) |
| F5 / F8 / F7 / Shift+F7 | while debugging: continue / step over / step into / step out |
| Shift+F5 | stop debugging |
| Shift+F12 | Find Usages: the occurrences of a name in the PHP, Python, JavaScript, TypeScript, SQL, markup, style and JSON files, in Markdown and BareDown documents (code and link targets) and in Mustache and Twig templates, listed in the Search tab. Plain text has none. Generated lock files such as `package-lock.json` are not read |
| Ctrl+Alt+J | select the word at the cursor, then each next occurrence of the selection |
| Ctrl+Shift+Alt+J | select all occurrences of the selection, or of the word at the cursor |
| Escape | end the extra carets, the cursor stays |
| Backspace, Delete, Return, Tab, arrows, Home, End, typing | act at every caret (Delete at the end of a line joins the next line) |
| F9 | toggle breakpoint on the cursor line |

## Multiple cursors

All of it is in Edit > Multiple Cursors, in the keys above and in the Howl commands of the same names
(`editor-select-next-occurrence`, `editor-select-all-occurrences`, `editor-add-caret-above`, `editor-add-caret-below`,
`editor-split-selection-into-lines`, `editor-toggle-column-mode`):

- **Next occurrence** (Ctrl+Alt+J): with nothing selected the word at the cursor, then each further occurrence of the
  selection, one caret for each. **All occurrences** (Ctrl+Shift+Alt+J) selects every occurrence at once.
- **Carets above and below** (Ctrl+Alt+Up and Down) and **Alt+click** (or Ctrl+Shift+click, for desktops whose window
  manager keeps Alt) place carets by hand; a click on a caret takes it away, and a drag makes the caret a selection.
- **Split selection into lines** (Shift+Alt+I) turns a selection over several lines into one caret per line. Select All
  followed by it gives a caret on every line; a selection that ends in column 1 of a line has no caret on that last line.
- **Column mode**: Alt+Shift+drag or Ctrl+middle-button drag selects a box of carets; with Edit > Multiple Cursors >
  Column Selection Mode on, a plain drag does.
- With several carets, typing, Backspace, Delete, Return, Tab, the arrow keys, Home and End act at every caret, and one undo
  takes the whole edit back. Escape ends the extra carets; Select Next Occurrence after Select All keeps one caret.
- The status line shows the number of carets and column mode.

`tests/test_ui_frame_multicursor.py` drives all of it through the real keys (xdotool on Xvfb) and the menu;
`howl/spec/ui/multi_cursor_spec.moon` has the specs of the editor.

### Extending the menus

The menu kit is a tree: `manage.menus.menu("Tools")` (or `manage.menus.extend(...)`) adds a menu, a submenu or an entry; an entry
is a label, an action name, a target and an accelerator. The target is a method of the frame, `"howl:<command>"` for a Howl
command in the focused editor, or a function. `frame.rebuild_menus()` builds the menu bar again from the kit, and every entry
has its action, its accelerator and its place in Search Everywhere:

```python
frame.manage.menus.extend("Tools/Navigate", "Show Metrics", "show-metrics", show_metrics, "<Control><Alt>m", after="show-structure")
frame.rebuild_menus()
```

An entry may carry a `when` condition; a menu entry that is taken away gives its key back. The right-click menu of the editor
area is built the same way, on demand, from `manage.contexts` (the entries of the things under the pointer come first, then
the entries of the application).

## BareDown: our own markup language

BareDown is not Markdown. Its grammar is line based, implemented in `ogmkdev/baredown.py`:

| Syntax | Meaning |
|---|---|
| `= Title` | heading, level 1 (`==` level 2, up to six `=`) |
| `**bold**` | bold text |
| `//italic//` | italic text |
| `\|code\|` | inline code |
| `[[Page]]`, `[[Page\|label]]` | link to a page, optional label |
| `- item` | bullet list item |
| `+ item` | ordered list item |
| `> text` | block quote |
| `%% text` | comment, not rendered |
| `----` | horizontal rule (four or more dashes alone on a line) |
| `~~~ lang` … `~~~` | fenced code block; the language is optional |

Paragraphs are lines up to the next blank line. Files use the extensions `.bd` and `.baredown`.
`baredown.to_html()` renders a document; `baredown.problems()` reports unclosed code blocks.

## Languages

| Language | Current source | Next step |
|---|---|---|
| ECMAScript (JavaScript) | lexer ported from KDevelop's QML/JS lexer; recursive-descent parser for ECMAScript 2022 (`ogmkdev/parsers/javascript.py`) for the syntax diagnostics; KDevelop's ES5 LALR driver kept as the reference (`tools/generate_ecmascript_tables.py`); own highlighting | - |
| BareDown | own tokenizer, parser and HTML renderer | - |
| SQL (Oracle, Apache Hive, MySQL, MariaDB, MSSQL, PostgreSQL) | lexer rules and keyword list ported from Howl, `ENGINE=` checks, own highlighting | - |
| PHP | own parser (`ogmkdev/parsers/php.py`), which recovers after a syntax error; the index, Find Usages, the feature checks and Organize Imports read its tree; heredoc and nowdoc scanner; highlighting by Howl | - |
| Python 2 / 3 / PyPy | dialect detection; highlighting by Howl | own parser |
| TypeScript, TSX, JSX | own lexer (`ogmkdev/lexers/typescript_lexer.py`); the parser of `ogmkdev/parsers/javascript.py` reads TypeScript when typed (types, interfaces, generics, enums, namespaces, decorators, `import type`, `as`, `satisfies`) and JSX; syntax diagnostics for .ts, .tsx, .jsx and .js | - |
| Mustache, Twig | detection of compound extensions, templates; highlighting of the base language; references of the names in the tags | own grammar |
| Markdown, HTML, CSS | Howl highlighting; Markdown: preview, references in code and link targets; XML, SVG and HTML: structure, element menu (selectors, XPath), diagnostics; CSS: brace diagnostics, references | - |
| C++ | KDevelop `plugins/clang` in the source tree | rewrite to Python or bind |
| Java | excluded | - |

### Languages inside languages

The text of a PHP **heredoc or nowdoc whose label names a language** is a text of that language: `<<<SQL`, `<<<MYSQL`,
`<<<HTML`, `<<<JS`, `<<<CSS`, `<<<JSON`, `<<<XML` ... (`LABELS` in `ogmkdev/injection.py`, in any case; `EOSQL`, `SQL2`,
`SQL_QUERY` and `END_HTML` name the same language, `EOT`, `TEXT` and `SQL_HTML` name none). It gets what a file of that language
gets, and the editor keeps the languages apart:

- **Colours**: the part is lexed by the lexer of its Howl mode (the same one that colours a `.sql` or `.html` file), the PHP of its
  interpolations (`$name`, `{$expression}`, found with the rule of Howl's PHP lexer) keeps the colours of PHP.
- **Howl has one mode per region**: `buffer:mode_at` tells `sql` inside the text of a SQL heredoc and `php` in its `{$table}`, so
  what Howl does by the mode at a position follows the language of the part: completion (the completers of the mode), comment
  toggling (`--` in SQL, `<!-- -->` in HTML, `//` in PHP and JavaScript), auto pairs, the word pattern and the mode's
  configuration. This is Howl's own mechanism for a language inside another (the styling of an embedded part is a nested one,
  marked `<mode>|embedded`, see `howl/lib/howl/syntax_spans.moon`); there is no lexer, tokenizer, syntax tree or parser of our own
  for it, only the real heredoc scanner (`ogmkdev/heredoc.py`) and the real lexers.
- **Code templates**: Ctrl+Space offers the templates of the language at the cursor, so `sel` is `select` in a SQL part and `fo`
  is `foreach` in the PHP around it, and neither is offered in the other's place. The frame sends one set per Howl mode (a row
  `@sql` begins the set of a mode, `ogmkdev/templates.py` `part_rows`).
- **The mouse**: every pointer row carries the mode at the place and the mode of the file (`Place.mode`, `Place.host`,
  `Place.embedded`), and the things that can be touched are asked by that language: in a part of markup (HTML, XML, CSS) the
  references to files (`href`, `src`, `url(...)`) and ids are those of a markup file whatever the file is, in a part of SQL or
  JavaScript the index is asked for the declarations of that language only, and the paths that PHP builds from `__DIR__` are the
  PHP's only. Ctrl+right-click on an element of an HTML part opens the element menu (selectors, XPath) with the line of the file.
- **Diagnostics**: each part is checked as a file of its language is (JSON and XML syntax, duplicate ids, CSS braces, JavaScript
  syntax, the `ENGINE=` checks of SQL) at its line of the file; its PHP is made names of the same length first (digits for JSON),
  each hole with a name of its own, and nothing is reported at the PHP of a hole. The severities are the ones of the check
  (`ogmkdev_diagnostic_<code>`).
- **TODO words**: the comments of a part are those of its language (`-- TODO` in SQL, `<!-- TODO -->` in HTML); the other
  heredocs and nowdocs are strings of the PHP, and a line in one that looks like a comment (`// TODO`) is text.

The frame sends the colours of the file with the parts as rows `start stop @mode` followed by the rows of the holes
(`ogmkdev/syntax.py`), the tests are `tests/test_injection.py` (no window), `tests/test_ui_frame_parts.py` (a real frame, real
mouse and keys) and `howl/spec/syntax_spans_spec.moon` and `howl/spec/editing/templates_spec.moon` on the Howl side.

## Base and source origins

- `kdevelop/` is a copy of https://github.com/KDE/kdevelop at commit `e09ea0cf`, imported as plain
  source. The GitHub fork relation is not set up; `kdevelop/FORK.md` records the pin.
- The ECMAScript lexer in `ogmkdev/lexers/ecmascript_lexer.py` is a port of
  `kdevelop/plugins/qmljs/.../qmljslexer.cpp`. Differences are documented in the module.
- The SQL lexer rules and keyword list in `ogmkdev/lexers/` are ported from Howl
  (https://github.com/howl-editor/howl, MIT). Howl's runtime is not used.
- The GDB/MI parser is tested against the transcripts in KDevelop's own tests
  (`kdevelop/plugins/debuggercommon/tests`, `kdevelop/plugins/gdb/unittests`).
- Attribution: `THIRD_PARTY_NOTICES.md`.

## License

The project is distributed under the **GNU GPL, version 2 or later** (`LICENSE`).

Rewritten KDevelop code is a derivative work of GPL-licensed code, so the combined project must be
GPL-compatible. An MIT license is only possible for code written from scratch without KDevelop
sources. Howl's MIT-licensed parts fit into a GPL project.

## Configuration

The only configuration file format is `.editorconfig`:

```ini
[*.{php,mustache.html}]
ogmkdev_language = php

[*.sql]
ogmkdev_language = sql
ogmkdev_dialect = mariadb

[*.js]
ogmkdev_language = wscript      # JScript dialect of ECMAScript
```

Run and debug configurations are JetBrains XML under `.run/*.run.xml`. Run > Edit Run Configurations... makes them: the type of a
new configuration is chosen in the list of types, and each type names what debugs it. A debug configuration has the type
`OgmkdevGdbConfigurationType` (options `PROGRAM`, `ARGUMENTS`, `DEBUGGER`, `WORKING_DIRECTORY`, and its variables) or
`OgmkdevXdebugConfigurationType` (options `SCRIPT_NAME`, `PARAMETERS`, `INTERPRETER`, `PORT`, `WORKING_DIRECTORY`, and its
variables); `PythonConfigurationType` and `ShConfigurationType` are run only. `DEBUGGER` is the gdb to start (`gdb-multiarch`, the
path of one; `gdb` when empty) and `INTERPRETER` the PHP that runs the script (`php` when empty); `$PROJECT_DIR$` is the
project folder in each of the paths and arguments.

## Project tools

- **Index** (`ogmkdev/index.py`): symbols of PHP (classes, interfaces, traits, enums, functions, methods,
  constants, properties, namespaces and `use` imports resolved), Python and JavaScript/TypeScript
  (classes, interfaces, functions). Files keep their size and modification time: `refresh()` re-reads
  only changed files, saving a file invalidates that file, and a JSON cache keeps the index between
  sessions (`$XDG_CACHE_HOME/ogmkdev/`).
- **Thread services** (`ogmkdev/service.py`): background work runs in a thread of its own, as a subclass of the base
  class `Service`. `request` starts a job with plain arguments; the latest request made while a job runs waits for it.
  `cancel` ends the running job without a result, and `shutdown` ends the service when the window closes, so no job
  starts afterwards. The index build (`ogmkdev/indexbuild.py`) is the first service; Tools > Index > Stop Indexing cancels it.
  Threads keep the window responsive and make a build cancellable, but they do not speed up the parsing: Python runs
  one thread of Python code at a time.
- **Type hierarchy** (Tools > Navigate > Show Type Hierarchy): supertypes and subtypes, transitive, and
  the dependencies of the class under the cursor. Items navigate to their declaration on activation.
- **Class diagram**: the Hierarchy tab draws the inheritance levels as columns, the class in the middle, the
  supertypes on the left and the subtypes on the right. An inheritance edge is an orthogonal line that ends in a
  hollow arrow at the supertype. The diagram zooms with its buttons or with Ctrl and the mouse wheel (50 to 200
  percent), and a click on a class opens its declaration. The geometry is in `ogmkdev/diagram.py`.
- **Implementations** (Ctrl+Alt+B): all classes that extend or implement the type under the cursor.
- **Search in files** (Ctrl+Shift+F): text or regular expression over the project, results in the
  Search panel.
- **Inspections** (Tools > Index > Inspect Project): diagnostics of every indexed file plus unresolved
  supertypes; results in the Problems panel. The hidden folders (see *Hidden folders* below) are left out, unless the setting
  `ogmkdev_inspect_hidden` is `on` or the command Tools > Index > Inspect Project and Hidden Folders is used (once).

## Projects, run configurations and imports

- **Recent projects** (File > Open Recent): the projects opened last, from the projects file (`projects.json`
  in the configuration folder). Started without a folder and without files, the frame shows a start window with
  them and the current folder; choosing one opens it.
- **Attached folders**: File > Add Folder to Workspace adds a folder to the project. The attached folders are kept
  in the project's `.editorconfig` as `ogmkdev_attached_folders`, relative to the project, and the Project Settings
  dialog (Settings > Project Settings..., File Tree > Folders) lists, adds and removes them.
- **Linked projects** (File > Linked Projects...): a project can be linked to other projects, as JetBrains modules
  are linked through their `.iml` files. The links are kept in the projects file; opening the project brings the
  folders of its links in. A link is not transitive, and it does not change the other project.
- **Project settings apply to every folder of the project**: a file in an attached folder takes the project's
  `.editorconfig` (PHP version, diagnostics) unless its own folder has an `.editorconfig`; the global preferences
  apply to the inspections as they do to the editor.
- **Run configurations** (Run > Edit Run Configurations...): the dialog makes and edits the configurations of the project in
  `.run/<name>.run.xml`. The **type** of a new configuration is its debugger, chosen in the list of types: *Shell script (no
  debugger)*, *Python script (no debugger)*, *Native program (GDB)*, *PHP script (XDebug)* and *Unit tests (no debugger)* (see
  Unit tests); each type has the fields of its
  own besides the working folder and the environment (one `KEY=VALUE` per line). A shell script's command is its script text and
  its arguments are the positional parameters: write `"$@"` in the command to pass them on. A native program has its program,
  arguments and the debugger to start (`gdb` or another, e.g. `gdb-multiarch`); a PHP script has its script, arguments, PHP and
  the port XDebug connects to (empty or 0 is a free port, which the script is told). The name is the file name, and the name and
  the type do not change when the configuration is edited; what the form does not show stays in the file. A configuration of a
  type that is not listed is shown, and edited in its file. In the Run tab, Run starts the selected configuration and Debug
  (Shift+F9) debugs it; a configuration that cannot start (a program that is not built, a debugger that is not installed, a
  port that is no port) says so on the status line before anything runs, and a debugger that is not installed is said when the
  configuration is saved.
- **Import KDevelop Project** (File > Import KDevelop Project...): the launch configurations of a project file
  (`.kdev4`) with a native application type become run configurations in the project's folder; the folder opens as the
  project and its tree stays as it is. Other types are reported as skipped.
- **Import KDevelop Sessions** (File > Import KDevelop Sessions): the projects that were open in KDevelop's sessions
  (`$XDG_DATA_HOME/kdevelop/sessions`, the `sessionrc` file of each session) become recent projects. Projects already
  known keep their folders, and nothing is opened. KDevelop's `kdeveloprc` is not imported: it holds window layout only,
  and ogmkdev has no setting for it.
- **Import JetBrains Project** (File > Import JetBrains Project...): the folder opens as the project. Its shared run
  configurations (`.run` and `.idea/runConfigurations`) are used where they are, nothing is copied. The configurations
  that can run here are reported; the others are listed. Module files, code styles and the workspace are not read.
- **Index overview** (Tools > Index > Show Index Overview, the Index tab): files, symbols and references per project folder and
  per folder directly below it, as bars scaled to the largest folder. A hidden folder (indexed, not shown in the tree) is set in
  italics and says *hidden*.
- **Resources** (Tools > Show Resources, the Resources tab): the memory and the threads of the IDE and of the program
  the Run tab started, and the size of the index. The tab refreshes every two seconds while it is shown.
- **Services** (Tools > Show Services, the Services tab): everything that works on its own, in one table: the index build,
  the syntax colours of the editor, the watcher of the folders, the process of the Run tab, a debug session and each unit
  test runner (`tests:NAME`, looked for when the tab is shown, and again by Run all). A row has the group and the kind of
  the service, what it is now (running, idle, stopped or failed), a bar in the accent of the palette while it reports its
  steps (a block that moves along while it does not know them yet), a line of detail (what the last run of a test runner
  came to, the process of a run and the processes in its group) and how often it was started. Start, Stop and Restart act
  on the selected service, and Stop all ends every service that runs. The buttons say what can be done: the syntax colours
  are driven by the editor, so they are shown without controls. The services are adopted into the service manager
  (`manage.services`, see `ogmkdev/frame/services_tab.py`), so the buttons are its `start`, `stop` and `restart`, the same
  calls a `ctl` line (`services.ctl("stop tests:unittest")`) or an extension makes. Nothing announces a change: the tab asks
  the manager once a second while it is shown, and again a moment after a click (a job ends at its next check). What a
  service's owner says on the status line (the Run tab, the Tests tab) stays there; a refusal is always said.

  ![The Services tab: the index build three steps of ten along, the watcher, the process of a run configuration, a runner that finished and one that runs](samples/shop/screenshots/services.png)

  ![The same in the dark mode](samples/shop/screenshots/services-dark.png)
- **Staging** (Tools > Staging > Show Staging, the Staging tab): one or several machines, each reached through its Podman socket
  (`podman system service`), with what runs on them. The tab is the tree element of the project explorer
  (`ogmkdev/frame/explorer_tree.py`, which the explorer of File Tree is made of too), but its rows are no folders: a machine has a
  rack for its symbol, below it the categories *Pods* and *Containers* with a capsule and a cube, and a pod holds its containers.
  A row says in words what it is (`running`, `exited (1)`, `paused`, `created`) in the colour of its state, and the check mark
  of the last column is *running*: a click on it starts what is stopped and stops what runs, as do the buttons Start and Stop for
  the selected row and Tools > Staging > Start Selected and Stop Selected. **Starting and stopping is all the tool does to a
  machine**: it removes, kills, pauses, restarts and pulls nothing, and shows no logs (a stop gives a container ten seconds to end).
  The bar above the tree has the sentence about the selected row (the image, the ports, how long it has run) and how many
  machines answer. A machine that does not answer is one row with the reason under it, and the others are shown; a row of the
  settings that is no connection is told under the tree.

  The machines are the rows of `ogmkdev_staging_connections` (Settings > Project Settings... > Staging / Machines, *Add a
  machine*; in Settings > Preferences they are the machines of every project that has none of its own), each a `NAME=ADDRESS`; the
  address is one of

  | Address | The machine |
  |---|---|
  | `unix`, `default` | the Podman socket of the user (`$XDG_RUNTIME_DIR/podman/podman.sock`, `/run/podman/podman.sock` for root) |
  | `/path/podman.sock`, `~/path`, `unix:///path` | another socket of this computer |
  | `ssh://[user@]host[:port]/path/podman.sock[?identity=KEYFILE]` | the socket of another computer, through a tunnel (`ssh -L`) that the tool makes and ends |
  | `tcp://host:port` (or `http://`) | the API on a port; **not encrypted** |

  **No secret is kept anywhere.** A connection has no password: an address with `user:password@`, an option such as `password`,
  `token` or `key`, and `https://` are refused, with a reason that never repeats the secret, by the settings dialog and also when
  a file that was written by hand is read. ssh runs with `BatchMode=yes`, so it never asks: the keys are those of the ssh agent
  or the key file that `?identity=` names (only its path is kept), and a host that wants more is a machine that is unreachable.
  Everything said over `tcp://` can be read and changed on the way: use it on a trusted network, and ssh for the rest.

  The machines are asked in a thread of their own (`StagingService` in `ogmkdev/staging.py`, no GTK), all at once, so a slow
  machine or a tunnel that is being made never holds the window: when the tab is shown, by Refresh, after every start and stop,
  and every `ogmkdev_staging_refresh` seconds (15; 0: only when told) while the tab is on top; a machine may take
  `ogmkdev_staging_timeout` seconds (8). A refresh keeps the selected row and the rows that were closed. The service is one of the
  Services tab (`staging`): Start asks the machines, Stop gives up what is not done. The Podman client (`ogmkdev/podman.py`) speaks
  the libpod API over the socket with the standard library only, and asks in the version the service says it has.

  ![The Staging tab: two machines with their pods and containers, and one that does not answer](samples/shop/screenshots/staging.png)

  ![The same in the dark mode](samples/shop/screenshots/staging-dark.png)
- The inspection of a project is Tools > Index > Inspect Project; it covers every folder of the project that is shown. The hidden
  folders are inspected with Tools > Index > Inspect Project and Hidden Folders, or by `ogmkdev_inspect_hidden = on`.
- **Background services** (Run tab): a configuration started from the Run tab runs in a process group of its own.
  Run > Stop Process ends the whole group, also a service whose shell has ended (a command with `&`, such as
  `php -S localhost:8000 &`). Closing the frame ends the service too.
- **PHP paths**: a Ctrl+click on a path that a PHP file builds from its own folder, such as `__DIR__ . "/style.css"`
  or `dirname(__FILE__) . '/x.php'`, opens that file next to the PHP file.

## Settings

Two scopes use the same keys, and both are EditorConfig files:

| Scope | File | Applies to |
|---|---|---|
| Global (Settings > Preferences) | `$XDG_CONFIG_HOME/ogmkdev/.editorconfig` | every file |
| Project (Settings > Project Settings...) | `.editorconfig` in the project root | files below the root |

A `.editorconfig` in a subdirectory still wins for its files. Setting a value to its default removes
the key, so it is inherited again. Error hinting has its own dialog (Settings > Error Hinting), and
every check can be turned off or set to error, warning or hint:

```ini
[*]
ogmkdev_diagnostics = on
ogmkdev_diagnostic_php_function = warning
ogmkdev_diagnostic_php_match = off        # per PHP feature: ogmkdev_diagnostic_php_<feature>

[*.php]
ogmkdev_dialect = 8.6                     # PHP version of the files
```

**How a setting is shown.** The dialogs (Settings > Preferences, Settings > Project Settings...) edit a model of the OtherSettings
library (`ogmkdev/othersettings`, a Python port of the Java library of that name): one provider for each setting, and the provider's
`SettingsTyp` says which values it takes and how it is shown. A setting names no control. It has a *UI reference*, the name of
the control (`Setting.ui`; when it names none, `settings.ui_of` takes the one that fits its type and its choices), and the dialog
(`ogmkdev/frame/settings_dialog.py`) knows the references by name. A text that holds a list ("tests,test,spec") is not edited as
text: a list is rows, each with a button that removes it, and *Add row* below (Enter in a row opens the next one). The file keeps
the same text as before, so nothing in an existing `.editorconfig` changes.

| UI reference | Control | For |
|---|---|---|
| `switch` | a switch | a bool (`true`/`false`), and a choice that is `on` or `off` |
| `segmented` | buttons side by side, one of them down | two to four short choices: cursor shape, indent style, line endings, charset, the severities |
| `dropdown` | a drop-down | the other choices (the PHP version) |
| `spin`, `colour` | a spin button, a colour button | a number, a colour |
| `rows` | rows of a text, *Add row* | a list of names: the folder lists, the ignored names |
| `rules` | rows of a name and a role, buttons that move a row up and down | the folder rules (the first row that fits wins, so the order counts) |
| `pairs` | rows of a keyword and a priority | the TODO keywords |
| `folders` | the attached folders, *Attach a folder...* | the folders attached to the project |
| `connections` | rows of a name and an address, *Add a machine* | the machines of the Staging tab (a row with a password is refused) |
| `check`, `entry` | a check box, a text line | a setting that names it; `entry` is the control of a plain text |

![The same controls in the dark mode](samples/shop/screenshots/settings-controls-dark.png)

A part of a page that is no setting is a **panel** (`settings.Panel`: no value, a UI reference and the settings it shows or edits):
the explorer at the top of File Tree (project settings only), and above the six settings of each TODO style the preview *How it
looks*, which follows them (`textstyle`). `settings.page_order` says where a panel stands; the model knows no GTK. In the model
the list type is `SettingsTyp.LIST` (`StringListProvider`, `PreStoredSettings.set_list` and `get_list`). Unlike the Java library,
an empty list is a value, because a project may ignore nothing.

A new reference is a function that makes the control, registered by name. A setting that names it (an extension adds one with
`manage.settings.option(..., ui="stars")`) is shown with it; a name nobody registered is shown the way the setting's type is:

```python
from ogmkdev.frame.settings_dialog import register_ui

def stars(dialog, setting):                  # the setting (or the Panel) the control is for
    ...                                      # dialog.text_of(setting): what the dialog holds, as the text of the file
    return control                           # dialog.changed(setting, text): the person chose this text
                                             # dialog.follow(key, update): call update when the setting `key` changes

register_ui("stars", stars, wide=False)      # wide: below the label, as wide as the page (a list, the explorer)
```

**The folders of the project** are managed in Settings > Project Settings..., which opens on File Tree. At the top of that page is
the explorer of the project's folders (`ogmkdev/frame/explorer.py`), so there is no folder manager of its own: the project folder
and the folders attached to it as a tree, a folder's name in the colour of its role (the colours of the Files tool), the role in
words next to it, and a check mark for whether it is shown. What is not shown is dimmed: the ignored folders (`node_modules`,
`*.iml` ...) and the folders and files whose name starts with a dot (only `.editorconfig` is shown) are struck through as well, the
hidden folders (`vendor`, `include` ...) are not, because they are still known to the index.
Select a folder, then the buttons under the tree say what it is:

| Button | What it writes |
|---|---|
| Automatic | no rule of its own: the rule of a folder above, or the names in the settings (a folder called `tests`), decide |
| No role | the rule `NAME=none`: no role, whatever its name and whatever the folders above say |
| Source, Test, Build, Artifacts, Assets | the rule `NAME=ROLE`; the folder and everything below it have that role |
| Hidden | adds the path to the hidden folders (`ogmkdev_hide`): not in the tree, not searched, not inspected, but **indexed** |
| Ignored | adds the path to the ignored folders (`ogmkdev_exclude`): not in the tree, not indexed, not searched |

**Hidden folders** (Settings > File Tree > Hidden: the list `ogmkdev_hide` and the switch `ogmkdev_inspect_hidden`) are for the code
a project uses but does not work in, such as `vendor` or `include`. What a hidden folder declares is in the index, so a class that a shown file extends resolves, completes and has its hover, and a Ctrl+click, a middle
click or the context menu of the word (Go to Definition, Open Definition Beside, Find Usages) goes into the hidden file, which then
hangs loose below Loose files while it is open; the usages of a name are found in the hidden files as well, and the hover underline
is the same. What a hidden folder is not: it is not in the Files tree and not in Quick Open or the TODO list, not searched by
Search in Files, not inspected by Inspect Project (unless `ogmkdev_inspect_hidden` is `on` or the command Inspect Project and Hidden
Folders is used), not documented by the HTML export, and its directories are not watched (a change there is read by the next index
build: Refresh Index, or any change in a shown folder). *Ignored beats hidden*: a path that is both is ignored; a dot folder is
never indexed whatever the lists say. A hidden folder has no role while it is hidden (like an ignored one), but a rule that names it
stays in the settings and counts again once the folder is shown. A file can be hidden as well as a folder. The Index overview marks
a hidden folder.

The line under the buttons says what decides the folder ("web/css: assets, shown; rule 'web=assets', which applies to everything
below web"). The check mark of a row shows a folder or ignores it and keeps the role it has (a hidden folder is shown by it). Showing
a folder that an entry like `vendor` hides shows every folder with that name, and a note says so. Everything is written to the settings the dialog holds, so the lists
below the explorer (the folder lists, the rules, the hidden and the ignored folders) change with it, and the explorer follows when a row of them is
added, edited, moved or removed; nothing reaches the `.editorconfig` before Save. After Save the Files tool, the run list and the index are built again from
the new settings, and an open file that is no longer shown hangs loose below Loose files. `ogmkdev/folderconfig.py` turns a click
into the new texts of the settings (it knows no GTK), and `Workspace.decide`, `Workspace.excluded_by` and `Workspace.hidden_by` say what decided.

**Folder rules** (Settings > File Tree > Rules, `ogmkdev_folder_rules`): in the dialog a rule is a row, a name and a role to choose,
with buttons that move it up and down; in the file they are `NAME=ROLE` pairs separated by `;`, for example
`*_api=build; ui_*=assets; tests=none`. NAME is matched against the folder's path and against its name, with `*` and `?`.
ROLE is `test`, `source`, `build`, `artifacts`, `assets` or `none`. A rule applies to the folder it names and to everything below
it: the folder's own rule is looked at first, then the rule of the folder above, and so on. At one folder the first matching rule of
the list wins. A rule beats the default folder names, so `src=build` makes `src/tests` a build folder, and `tests=none` takes the
role from `tests/unit` as well; `none` leaves the folder without a role. A name with `*`, `?` or `[` in it is escaped by the explorer.
The values of the folder rules and of the attached folders keep their case in the `.editorconfig` (a folder called `Resources` is
still called that when it is read back).

**The pages of the languages** (Settings > Preferences and Settings > Project Settings..., below *Languages*): a page for each
language the program supports, and the dialects of SQL (MySQL, MariaDB, MSSQL, PostgreSQL, Oracle, Apache Hive) as pages below
*SQL*. The table of them is data, `ogmkdev/langpages.py`: a language that the program supports has a row there (the file
extensions it is detected by, its versions) and so a page, and the dialog has no code for a single language. The pages are PHP,
Python, ECMAScript, JSX, TypeScript, TypeScript JSX, SQL, Go, Rust, Zig, Ruby, Lua, MoonScript, CoffeeScript, Cython, Dart, Nim,
Pascal, Lisp, Terraform, YAML, HTML (and its layers Mustache and Twig), Jinja2, ERB, HAML, Jade, Vue, Svelte, CSS, SCSS, Sass,
LESS, JSON, XML, XML Schema, XSLT, SVG, Markdown, BareDown, Gherkin and plain text. PyPy has no page of its own, because it has no
file extension (a file is PyPy by its shebang, `#!/usr/bin/env pypy3`, or by `ogmkdev_language = pypy`): its files are the ones of
the Python page. There are none for C and Java, which the program does not support.

A page has the same settings for every language, where they make sense for it:

| Setting | In the file | What it is |
|---|---|---|
| Version | `ogmkdev_dialect` | the PHP version (7.4 to 8.6), Python 2 or 3, the ECMAScript edition, the SQL dialect of the files that do not name one |
| Indent style, Indent size | `indent_style`, `indent_size` | *Inherit* until it is set; the page sets only what it says |
| Built-in templates | `ogmkdev_templates_off` | a switch for each built-in template of the language; a template that is switched off is not offered |
| Your templates | `ogmkdev_template_<trigger>` | rows of a trigger and a body, one property for each template (see *Templates*) |

What a page sets is written to **the section of the language's files**: `[*.{py,pyw,pyi}]` for Python, `[*.{php,phtml,php5}]` for PHP,
`[*.mysql.sql]` for the MySQL page (the files that `languages.detect` takes for a dialect by their name), `[*.mustache.*]` for the
Mustache layer. That is how EditorConfig scopes a setting to a kind of file, so the program reads the settings of a file the way it
always did, and the file stays a plain `.editorconfig`:

```ini
[*.{py,pyw,pyi}]
ogmkdev_dialect = 2
indent_style = space
indent_size = 2
ogmkdev_templates_off = ifmain
ogmkdev_template_pr = print(${value:x})$0
```

A value that is *Inherit* (a size of `0`) is not written, and its key goes from the file. A page shows what the section of its own
files says, while the program reads a file by every section that matches it: a hand-written `[*.py]` still applies, but the Python
page does not show it as its own. A **new section is written before the narrower sections** of the file, because the later section
wins in EditorConfig: a `[*]` after a `[*.py]` would overrule it, so `[*]` goes before `[*.py]` and `[*.sql]` before
`[*.mysql.sql]`. The sections of the **global** file apply to the files they match as well (only its `[*]` did before): a `[*.go]`
in `$XDG_CONFIG_HOME/ogmkdev/.editorconfig` is the way Go is indented in every project. The search of the dialog finds a setting by
its name and by the page it is on (*template* lists the templates of every language).

## PHP versions

`php_features.py` detects the syntax and library features of PHP 8.0 to 8.6 on the parse tree of
`parsers/php.py`. Each feature is checked against the file's PHP version (`ogmkdev_dialect`).

- 8.0: attributes, nullsafe `?->`, `match`, `throw` as expression, named arguments, constructor
  promotion, `$object::class`, catch without a variable.
- 8.1: enums, readonly properties, first-class callables `f(...)`, `never`, intersection types,
  `0o` octal, `final const`. 8.2: readonly classes, DNF types, `true`/`null`/`false` types.
  8.3: typed class constants, `#[\Override]`, `$c::{$name}`. 8.4: property hooks, asymmetric
  visibility, `new` in a chain without parentheses, `#[\Deprecated]`.
- 8.5: pipe operator `|>`, `clone($x, [...])`, `#[\NoDiscard]`, closures in constant expressions,
  `array_first()` and `array_last()`.
- 8.6: partial function application with the `?` and `...` placeholders, default values for readonly
  properties, `clamp()`, `SortDirection`, `Time\Duration`, `Io\Poll`. Sources: php.net release notes
  for 8.5 and 8.6 and the RFCs they link. Some 8.6 details come from pre-release coverage; check the
  migration guide before relying on an edge case.

## Navigation, inspections and imports

- **Go to Definition** (Ctrl+B): the declaration of the name under the cursor. One match jumps; several
  are listed in the Search panel (classes first, then members with that name).
- **Go to Implementation** (Ctrl+Alt+B): the classes that extend or implement the type under the cursor.
  One implementation jumps; several are listed.
- **Inspections** (Tools > Index > Inspect Project) report, besides diagnostics: unused imports (warning),
  imports that the project does not define (hint), and concrete classes that do not implement a method of
  an interface or abstract class they inherit (error). The files of hidden folders are not inspected, but what they declare is
  known, so a shown class that extends a class of `vendor` has no unresolved supertype.
- **Organise Imports** (Edit > Organize Imports, Ctrl+Alt+O): sorts the top-level PHP `use` statements,
  drops unused ones and keeps `use function` and `use const`. Group imports (`use A\{B, C};`) are left
  alone.
- **Problems in the editor**: every diagnostic underlines its token (squiggle for errors and warnings,
  dotted line for hints). Hovering over the underline shows the message, the severity and the check code,
  as in KDevelop. `ogmkdev_diagnostic_marks = off` removes the underlines and their tooltips.
- **Search Everywhere** (Edit > Search Everywhere..., Ctrl+Shift+A) filters files, symbols, actions and
  settings while you type; **Quick Open** (File > Quick Open..., Ctrl+P) lists only files. Up and Down move
  through the list, Enter opens the entry: a file opens, a symbol is navigated to, an action runs, a setting
  opens its group in the settings dialog.
- **Structure** (left panel, Tools > Navigate > Show Structure, Ctrl+Alt+S): the elements of an XML, SVG or HTML file as a
  tree (tag, id, class), and the outline of a JavaScript or TypeScript file: its classes with their methods,
  accessors and fields, its functions and variables, and in TypeScript its interfaces, type aliases, enums and
  namespaces. A row opens its line. A script is read when the tab is shown, and again after each save.
- **Preview** (bottom panel, Tools > Navigate > Show Preview, Ctrl+Alt+P): the saved text of the focused file, drawn as it
  reads: a Markdown (`.md`) or BareDown (`.bd`) file with headings, bold, italic, code, lists, quotes, code blocks,
  rules and links; a Markdown image is placed in the text. An image file (PNG, JPEG, GIF, BMP, WebP, TIFF, ICO)
  opened from the project tree is shown as the picture, not in the editor. The page follows its file when it is
  saved. Links are shown but not followed, and Markdown tables are plain text. An SVG has no preview: it is text
  and stays in the editor.
- **The mouse in the editors**: what the index (or the text of the file) leads somewhere is underlined while the mouse is on it,
  and the mouse shows a hand: a name of a class, function, method or constant that the project defines, a file that
  a PHP file builds from `__DIR__`, a reference in an HTML, XML, SVG or CSS file (`href`, `src`, `url(...)`,
  `href="#id"`). The underline is a line in the colour of links, in the light and the
  dark palette (`flair.pointer-link` in the theme). Ctrl+click goes to it (several definitions are listed in the
  Search panel), a middle click opens it in the pane beside, and the right-click menu of the editor brings the entries of
  the thing under the mouse (open it beside, find usages, copy the path) above its own. A reference to a file that is not there
  is not underlined, and a click says so on the status line. Ctrl+click on a word that leads nowhere says "no definition of ..." there.
  **Beside** is the pane after the one the mouse was in (the editor area is split to the right when it has one pane; after the last
  pane comes the first). The place is shown there also when its file is open in the pane the mouse was in, or in another pane: a
  second editor of the file shows it, on the one text (what is typed in one is in the other), and the editor it was left from stays
  as it was; a file that the pane beside shows already is only brought to the front. A pane is the one in use as soon as a press with
  any button is made in it or its editor has the keyboard. What no editor shows (a folder, an image: the Preview page has it) makes no
  pane, and a pane that was made for a file that could not be opened goes again.
  What stays the editor's own, whatever is under the mouse: every Alt+click (an extra caret), Ctrl+Shift+click (an extra caret),
  Alt+Shift (a column), Ctrl+middle (a column), and the plain click while the column mode is on. The things are types
  with the methods `hover`, `dwell`, `click`, `ctrl_click`, `middle_click`, `double_click` and `context_menu`
  (`ogmkdev/kit/interact.py`), found by providers on the surface of the application (`ogmkdev/frame/things.py`); the frame
  only answers the mouse (`ogmkdev/frame/pointer.py`, `ogmkdev/frame/navigation.py`). Howl queues what the mouse does
  (`take_pointer`) and the frame answers it with the stretches to underline (`pointer_marks`); each window takes the
  events of its own files only, as the Howl library is one for the process.

  ![A class name under the mouse is underlined in the colour of links](samples/shop/screenshots/hover-link.png)

  ![The same in the dark mode](samples/shop/screenshots/hover-link-dark.png)
- **Documentation next to the mouse**: while the mouse rests on a word that the index declares (a class, function, method,
  constant ...) a small box shows the declaration and the first sentence of its doc comment; when the mouse stays, the whole
  comment: the description, the tags, where the word is declared, and the way on. Every word of that text that leads somewhere is
  a link, in the colour of links: the types of `@param`, `@return`, `@throws`, `@var` and the like (`array<string, Line>`,
  `?Shop\Cart|null`), the name after `@see`, `@uses`, `@link` and `@covers`, the `{@link Cart the cart}` of a text, and the
  supertypes of the declaration. An address (`@see https://...`) opens the browser. A click on a link shows the documentation of what it
  names in the same box, with Back and Forward at its top, so one can read through the classes; a word with several declarations is
  a list of them. The buttons below go to the declaration, open it beside, or find its usages. It is the box of the errors and hints
  too (a red, orange or grey stripe) and of the preview of a code template. It has the font of the desktop (the declaration and the
  code in it are monospace); it stays while the mouse is in it, goes a moment after the mouse has left the word and the box, and
  does not show while a dialog is open.
  `ogmkdev_hover_docs = off` (Settings > Editor > Mouse) switches it off. The boxes are of `ogmkdev/kit/interact.py` (`Toast`, `Ref`,
  `Link`, `Trail`); `ogmkdev/frame/documentation.py` makes the documentation ones (it knows no toolkit) and `ogmkdev/frame/toasts.py`
  draws them.
- **A colour for every language**: the tab of a file has a stripe on its top edge in the colour of the language of the file (a thin,
  dimmer one on a tab that is behind, a thick one on the tab that is shown), and the box of the documentation of a declaration has
  its stripe in the colour of the language of the declaration, so a PHP class, its SQL table and its TypeScript client are told apart at
  a glance. Every language of the settings has its own colour, and so has every dialect of SQL (`sql_mysql`, `sql_mariadb`,
  `sql_mssql`, `sql_postgresql`, `sql_oracle`, `sql_apache_hive`); a file of plain text has no stripe. The language is the one the
  frame finds for the file (`ogmkdev_language` of EditorConfig first, then the compound extension such as `.mysql.sql` or
  `.twig.html`, the extension and the first line), so a file saved under another name changes its stripe. The colours are in
  `ogmkdev/langcolors.py`: the same in the light and the dark mode, chosen so that no two look alike and each stands out from the
  chrome of every palette (`tests/test_langcolors.py` checks both).
- **Element menu** (Ctrl+right-click on an element in an XML, SVG or HTML file): the CSS selectors and the XPath
  expressions of the element (unique, explicit, implicit, full), its id, class and tag, and its location. A click
  copies the entry. `ogmkdev_markup_inspection = off` switches the element parts off; the outline of a script
  stays, and PHP files have neither.

  The selectors are made of what the elements are called (tag, id, classes, attributes) and never of the place among
  the siblings: there is no `:nth-child` and no `[2]`. *unique* is the shortest form that selects only this element: its
  id, its tag, a class or an attribute, or a few of them, with an ancestor in front when needed (`#main`,
  `input[name="user"]`, `.a p`, `section p`). *explicit* is the tag path from the root (`svg > defs > linearGradient`,
  `/svg/defs/linearGradient`), *implicit* the ids and classes of the elements that have them (`#main.page .item`), and
  *full* the tag path with the id, classes and attributes of every element (`svg > defs > linearGradient#grad`). Elements
  that look the same, such as the items of a list without ids, classes or attributes, cannot be told apart without
  counting: the forms then select all of them and the menu says how many (`CSS unique:  li   (3 elements)`). The
  attributes that count as names are all but `id`, `class`, `style`, namespace declarations and long values, the hooks
  (`data-testid`, `name`) and those that say what the element is or where it leads (`type`, `role`, `href`) first.
  Tests (`tests/test_selectors.py`) include a check of every form of every element by lxml (XPath) and soupsieve (CSS)
  when these are installed (`tests/test_selectors_engines.py`).

## Workspace and keyboard

- **Workspace** (JetBrains-style): source folders (`ogmkdev_source_roots`), test folders
  (`ogmkdev_test_roots`, shown in a different color), hidden folders (`ogmkdev_hide`, not in the tree, not searched and not
  inspected, but indexed) and ignored folders (`ogmkdev_exclude`, not in the tree and not indexed or searched). File > Add Folder
  to Workspace adds further project folders; each one is a top-level node in the Files tree.
- **New files and folders**: File > New File... and, in the Files tree, the right-click menu of a folder or a file (New File...,
  New Folder..., Rename..., Move..., Copy Path). The name is asked for in a small window and may name folders below the folder it goes into
  (`src/Cart.php`: the folders are made). The file is made from the file template of its extension, or is empty, and is opened;
  the folder is the one that was clicked, else the folder of the open file, else the project folder. A name that leaves the
  folder (`..`, a leading `/`, empty parts) or a file that exists is refused, and the status line says why.
  File > Save As... of a buffer that has no file yet (File > New Editor) opens the native dialog in the project folder with the
  name `untitled.txt`; the tab then takes the name of the file. Whatever is made, saved as a new file or changed by another
  program shows in the Files tree at once, and a folder that is open stays open (`ogmkdev/frame/files.py`,
  `tests/test_ui_frame_newfiles.py`).
- **Rename and move**: File > Rename... (F2) and File > Move..., and in the Files tree the right-click menu of a folder or a file
  (Rename..., Move...). They act on the entry that was clicked, else on the selected row while the tree has the focus, else on the open
  file. Rename asks for the new name in a small window that checks the name while it is typed: an empty name, `..`, a `/` or `\` in it,
  control characters, more than 255 bytes and the name of an entry that is there already are refused with the reason, and nothing
  changes. Move asks for the folder in the folder dialog of the program, which opens where the entry is; a folder cannot go into itself,
  nothing is overwritten, and a move to another disk copies and removes. A project folder, and a folder that holds one, is not renamed
  or moved while a window has it open. What follows the entry, in every window that shows it:
  - the **open editors**: the Howl buffer of an open file belongs to the new path with its text (also what is not saved), its undo history
    and its marks, and takes the mode of the new name (`Cart.txt` to `Cart.php`: the colours, the templates and the stripe of the tab
    are those of PHP); the tabs say the new name. The files that were open below a folder that moved follow the same way;
  - the **local history** of each file below the entry (it is kept by path, outside the project); when the new path has a history already,
    the two are one, in the order of their times;
  - the **Files tree** shows the new place and selects the entry. A folder that was open stays open and one that was closed stays closed,
    the other folders keep their state, and a file that moved out of the project hangs loose;
  - the **index**: a file is read again at once, the files of a folder in the background;
  - the **marks of the folders** that name the entry by a path (the roles, `ogmkdev_exclude`, `ogmkdev_hide` and `ogmkdev_folder_rules`,
    also those of what is below it): the `.editorconfig` gets the new path, so an ignored, hidden or marked folder stays so. A name or a
    pattern (`vendor`, `*.iml`) names every folder it fits and stays as it is; the status line says when one no longer applies to the
    entry, and when the entry is not shown at its new place. A folder that goes to the top level keeps no path mark, because a path with
    one name is a name for every folder of that name (the status line says so), and nothing changes while another project folder has the
    old path too. No `.editorconfig` is made or touched when no mark names the entry.

  What does **not** follow: the paths that are written in the files (PHP `use`, `include` and `require`, `import`, `href` and the
  like: the Search tab finds them), the run configurations, and every setting that names a path other than the marks of the folders.
  The names and the disk are `ogmkdev/fileops.py`, the marks `following` in `ogmkdev/folderconfig.py`, the histories `move` and
  `relocate` in `ogmkdev/history.py`, the frame side is `ogmkdev/frame/files.py`, and the editors follow through the embed function
  `rename_file` of Howl (`howl/lib/howl/application.moon`). Tests: `tests/test_fileops.py`, `tests/test_folderconfig.py` and
  `tests/test_ui_frame_rename.py`.

  ![The right-click menu of a file in the Files tree: New File..., New Folder..., Rename..., Move..., Copy Path](samples/shop/screenshots/tree-menu.png)

  ![The same in the dark mode](samples/shop/screenshots/tree-menu-dark.png)

  ![Rename checks the name while it is typed: a name that is taken is refused with the reason, and OK waits](samples/shop/screenshots/rename-dialog.png)

  ![The same in the dark mode](samples/shop/screenshots/rename-dialog-dark.png)
- **Keymap**: every action can be rebound with `ogmkdev_key_<action> = <accelerator>` in the global or the
  project EditorConfig; `none` removes the shortcut. Example: `ogmkdev_key_save_current = <Primary>s`.
- **Current line** is highlighted with the Eclipse color; switch it off with `ogmkdev_current_line = false`.
- **Syntax colours** are switched off with `ogmkdev_syntax_highlight = off`; the text keeps its mode, only its
  colours go. Both settings apply to the focused file and again when the settings are saved.
- **Problem underlines** can be switched off in EditorConfig (global or project): `ogmkdev_diagnostic_marks = off`.
- **Git** (Git tab in the left panel, Tools > Git > Show Git Changes, Ctrl+Alt+G): lists new, modified and
  deleted files of the workspace folders with their staged state. Stage and Unstage work on the selected
  rows, Diff shows the staged and unstaged changes (new files as a new-file patch), Commit... commits the
  staged files after asking for a message. The rows are coloured by the change: new and added files green,
  modified files blue, deleted files red, unless `ogmkdev_git_colors = off`.

## Packaging

`packaging/build-deb.sh` builds `dist/ogmkdev_<version>_all.deb` (tested), and `packaging/build-rpm.sh` builds the openSUSE
`.rpm` from `packaging/ogmkdev.spec` (built with rpmbuild on Ubuntu 24.04, where the extracted package starts the frame;
not yet installed on openSUSE). Both use `packaging/install-tree.sh`. See `packaging/README.md`.

`sh packaging/build-rpm.sh --native` also builds the native part from `native/`: the RPython library of the backend, the
glue and the controls. It needs the PyPy 2.7 toolchain, named by `PYPY` (the pypy binary), `RPYTHON` (the rpython folder)
and `PYLIB` (the py folder), and gcc. The package then holds the native libraries in `/usr/lib64/ogmkdev/native`, the
native Python files under `/usr/share/ogmkdev/native`, and `ogmkdev-native`, which runs the native checks. `--nodeps`
skips rpmbuild's check of the build requirements, for a gcc that has no RPM package. `packaging/build-native.sh` builds
the native part alone. The toolchain is not in the repository (see `native/README.md`).

## Panes, local history and autosave

- **Split the editor** (View menu): right, down, into four (2 x 2) or into six (2 x 3). Each pane has its
  own tabs; tabs can be dragged from one pane to another: a tab dropped on the tab bar of another pane is shown there, with its
  editor and the text in it that is not saved, and that pane is the one in use; a pane that has lost its last tab is closed. (The
  tabs of a window are not dropped into another window. A tab that is let go of anywhere else stays where it was.) Closing a pane
  (Ctrl+Alt+W or its close button) moves its tabs to the neighbouring pane, the one that takes its place: the files stay open, that
  pane is the one in use, and the keyboard is in the editor it shows.
- **Local history**: opening a file and every save keep a snapshot in `$XDG_DATA_HOME/ogmkdev/history`,
  outside the project. The History panel lists the revisions, shows the diff against the current text (or
  the patch set of a selection), reverts to a selected revision, and extracts a patch set (`.patch` file) from
  the selected or from all revisions. Edit > Export History as Patch... writes the whole local history of
  the current file as one git-style patch (`diff --git a/<path> b/<path>`), which `git apply` and
  `patch -p1` accept from the project folder.
- **Changed lines**: lines added, modified or deleted since the last save are marked in the gutter.
- **Autosave**: off by default. `--autosave` starts with it on, `--no-autosave` starts with it off; the
  setting `ogmkdev_autosave = on` makes it the default. Autosaves are kept in the local history too.
- **Index at startup**: `--clear-index` removes the index cache before the project is indexed;
  Tools > Index > Clear Index and Rebuild does the same while the editor runs.

## Templates

Every language has built-in templates (PHP, Python 2/3/PyPy, ECMAScript, TypeScript, TSX, JSX,
SQL with dialect variants, Markdown, BareDown, HTML, JSON, CSS, Mustache, Twig). Ctrl+Space shows the
templates whose trigger begins with the word before the cursor (`fn`, `class`, `div`, ...): a list of the
triggers with their descriptions, and beside it a big box with the **whole text of the selected template**, as it
will be put in. The places of the template are outlined in the box and a bar stands where the cursor will go
(`$0`). Up and Down choose another template, Tab, Enter or a second Ctrl+Space put the chosen one in, Escape
closes the popup. Any other word gets Howl's completion.

![The code templates beside the whole text of the selected one](samples/shop/screenshots/templates.png)

![The same in the dark mode](samples/shop/screenshots/templates-dark.png)

**While you type**, the templates are among the completions as well: after two letters the popup lists the templates whose
trigger begins with the word, each with its description beside it, ahead of the words of the file that have those letters in
them (`fn` offers the arrow function, and not first the word `DEFINE` that has an f and an n in it). Enter (the key that accepts
a popup, `popup_menu_accept_key`) puts the selected one in, with its places, as from Ctrl+Space; Ctrl+Space turns the list into the
one with the whole texts. The templates are those of the language at the cursor, so the text of a heredoc named `SQL` is offered
the SQL templates. Nothing is offered after a `.`, `->`, `::`, `$` or `\`, because a member, a variable or a name in a namespace
is no word for a template (Ctrl+Space still offers them there, because you asked).

Once a template is in, its **places** are walked with Tab: the first place is selected, so that typing
replaces its default; Tab goes to the next place, Shift+Tab to the previous one, and after the last place the cursor
goes to `$0` and the places end (Escape ends them where the cursor is; a click, another file or a cursor that
leaves the template end them too). The other places are outlined while they last. **Places of the same name are
edited together**: they are the carets of a multiple selection (see Multiple Cursors), so what is typed, deleted
or undone goes to each of them at once, and the text stays the same in all of them.

![The places of a template, the same name edited at once](samples/shop/screenshots/template-places.png)

![The same in the dark mode](samples/shop/screenshots/template-places-dark.png)

Templates are configured in EditorConfig as `ogmkdev_template_<trigger>` properties. Escapes
`\n`, `\t` and `\\` are allowed in the value. Sections select the files, and directories can be
scoped with globs such as `[legacy/**]` or `[**/templates/**]`:

```ini
root = true

[*.php]
ogmkdev_template_fn = fn(${args:$x}) => $0;

[legacy/**]
ogmkdev_language = php                 # every file under legacy/ is PHP
ogmkdev_template_todo = // TODO(legacy): $0
```

A configured template applies to every file its section matches, whatever the language, and
replaces a built-in template with the same trigger; the list shows it as "defined in .editorconfig".
You do not have to write them by hand: Settings > Preferences (or Project Settings...) > *Languages* > the language has a switch
for each built-in template of it, and *Your templates* as rows of a trigger and a body (Settings > Editor > Code templates is for
the ones of every language). `ogmkdev_templates_off = fn,if` in a section switches the built-in `fn` and `if` off for its files;
a trigger that is no trigger (it has to be lower case letters, digits, `-` and `_`) or is there twice is refused with its reason.
In a body, `${name:default}` is a place with its default text, and `${name}` is a place of the same
name: it shows the default of another place of that name (`<${tag:div}>$0</${tag}>` is `<div></div>`), or
as written when there is none. `$0` is where the cursor goes at the end, `$$` is a dollar in front of a
variable (`$${name:x}` is `$x`) and any other `$` is text. The lines of a template after the first one are
indented like the line that gets it.

The templates that Ctrl+Space offers are those of the language at the cursor: in a part of a file in another language (the text
of a PHP heredoc named `SQL`, see *Languages inside languages*) they are the built-in templates of that language, not the ones of the
file; a configured template belongs to the language of the file.

The popup is `howl/lib/howl/ui/template_popup.moon`, the places are `howl/lib/howl/editing/template_session.moon`, and
`howl/lib/howl/editing/templates.moon` ties them to Ctrl+Space. The templates among the completions of typing are
`howl/lib/howl/completion/template_completer.moon` (a completion that puts itself in has an `insert` function, which
`howl.Completer.accept` calls with the editor; the completion popup shows a second column for a completion that has a description;
its spec is `howl/spec/completion/template_completer_spec.moon`, and `Editors.completion_state` tells a test what the popup
lists). Their specs are `howl/spec/editing/templates_spec.moon`,
`template_session_spec.moon` and `howl/spec/ui/template_popup_spec.moon`; `tests/test_ui_frame_templates.py` drives the whole
thing through the real keys (xdotool on Xvfb).

## Layout of the repository

| Path | Contents |
|---|---|
| `ogmkdev/frame/` | GTK 4 window (`window.py` and its mixins): menus, panes, panels, debugging, index and project tools; `shell.py` shows the layout of the tool widgets (notebooks, drop strips, tool windows), `dock.py` is the frame's API for it (`add_tool`, `show_tool`, `tool_on_top`) |
| `ogmkdev/icons/ogmkdev/` | the icon theme of the frame: symbolic SVGs, drawn by `tools/make_icons.py`; `ogmkdev/frame/icons.py` installs it |
| `ogmkdev/kit/` | the kits: separate APIs (widgets, windows, dialogs, storage, settings, menus, interact, channels), standard library only, no kit uses another kit, nothing is an event (`tests/test_kit_rules.py` keeps these rules) |
| `ogmkdev/manage/` | only the facades that hold the kits together (Widgets, Windows, Dialogs, Storage, Settings), the service manager and `Manage`, which the frame makes once; no GTK |
| `ogmkdev/frame/adapters.py` | the GTK side of the Windows and Dialogs facades: `GtkToolkit` (makes, shows, measures and watches the windows) and `GtkDialogs` (shows the questions); `OwnFolderChooser` for a window that has no frame behind it |
| `ogmkdev/settings.py` | the settings schema (key, label, category, kind, default, UI reference), the panels, and how a text becomes a typed value; no GTK |
| `ogmkdev/othersettings/` | OtherSettings, ported from the Java library: typed providers (`SettingsTyp`), the settings that hold them |
| `ogmkdev/frame/services_tab.py`, `services_view.py` | the Services tab: the services of the frame adopted into the service manager, and the table with its own bar cell |
| `ogmkdev/podman.py`, `ogmkdev/staging.py` | the Staging tool without a window: the connections (unix, ssh tunnel, tcp; no secret kept), the Podman client (list, start, stop), and the machines with their pods and containers, asked by a service |
| `ogmkdev/frame/explorer_tree.py`, `staging_view.py`, `staging_tab.py` | the tree element of the explorer, taken out of it; the Staging tab built on it, and its service and menu entries in the frame |
| `ogmkdev/frame/settings_dialog.py`, `setting_controls.py` | the settings dialog and the UI references it knows (`register_ui`); the list as rows, the buttons side by side and the style preview |
| `ogmkdev/document.py` | document model (text, settings, language, diagnostics), no GUI |
| `ogmkdev/highlight.py` | highlighting spans from our own tokenizers, tag styles |
| `ogmkdev/baredown.py` | BareDown parser, tokenizer, HTML renderer |
| `ogmkdev/lexers/` | ECMAScript lexer (from KDevelop), SQL lexer and keywords (from Howl) |
| `ogmkdev/editorconfig.py` | EditorConfig parser, globs, hierarchy, settings |
| `ogmkdev/languages.py` | language registry and detection |
| `ogmkdev/heredoc.py`, `ogmkdev/sql.py` | PHP heredoc scanner, SQL dialects and engines |
| `ogmkdev/diagnostics.py` | diagnostics built from the modules above |
| `ogmkdev/templates.py` | variable-based templates |
| `ogmkdev/runconfig.py` | JetBrains run configuration model (XML) |
| `ogmkdev/debug/` | debugger interface, GDB/MI backend, DBGp (XDebug) backend; `launch.py` makes the engine (and the process it waits for) of a GDB or XDebug configuration, without a window |
| `ogmkdev/bridges/kdevelop.py` | reads `.kdev4` (KConfig) and extracts KDevelop's GDB/MI transcripts |
| `ogmkdev/editing.py` | line handling and charset on save |
| `kdevelop/` | KDevelop source tree (see `kdevelop/FORK.md`), the base being rewritten |
| `tests/` | unit tests and integration tests (GDB, XDebug, GTK under Xvfb) |

## Run and test

Use the interpreter that has PyGObject: `/usr/bin/python3.12` (the default `python3` has no `gi`).

```bash
/usr/bin/python3.12 -m unittest discover -s tests -t .
xvfb-run -a /usr/bin/python3.12 -m unittest discover -s tests -t .    # includes GTK tests
/usr/bin/python3.12 -m ogmkdev --folder path/to/project [FILE ...]      # start the editor
```

**Unit tests** (Tools > Tests, the Tests tab): every runner the project folder has is a row of the tab, and each runner
runs as a service in a thread of its own. Run all starts the runners side by side, Run selected runs only the selected
runner, and Stop selected or Stop all ends a run. PHPUnit (`phpunit.xml` or `vendor/bin/phpunit`), CasperJS (JS files that use
`casper.test.begin`), PhantomJS (scripts that use `phantom.exit` or `require('webpage')`, one run per script), Python
(pytest when it is configured, otherwise the `test*.py` files through `ogmkdev/junit_unittest.py`), Node (`node --test`
for `*.test.js` and `*.spec.js` files), Go (`go test -json` for `go.mod` projects), Rust (`cargo test` for `Cargo.toml`
projects) and Java (Maven or Gradle, reading their JUnit reports). A runner whose command is not installed is listed with
the reason. Stopping a runner ends its process group; a double click on a test opens its file at its line.

**Run configurations of unit tests** (type *Unit tests* in Run > Edit Run Configurations..., `OgmkdevTestsConfigurationType`,
options `RUNNER`, `PARAMETERS`, `WORKING_DIRECTORY` and its variables): a configuration names one of the runners above
(chosen from a list), the arguments that are added to its command, the folder whose tests it runs, and the variables the tests
get. Run in the Run tab (or Run selected on its row) runs the runners that the working folder has of that kind, with the
arguments, in the Tests tab: its row is named for the configuration, beside the rows of the runners of the folder, which Run all
runs and a configuration is not part of. Each is a service of its own (`tests:NAME`), and Stop in the Run tab ends it. The
arguments are those of the runner: `--filter NAME` (PHPUnit), `-k NAME` (pytest, and unittest, which accepts `-k` any number of
times: a part of the test id, or a pattern with `*`), `--test-name-pattern NAME` (Node test), `-run NAME` (go test), `NAME`
(cargo test), `-Dtest=NAME` (Maven), `--tests NAME` (Gradle); for the runners that end in files (Node test, CasperJS) they go
before the files. A configuration is run only, since the Tests tab is where its results are; to debug PHPUnit with XDebug, make
a PHP script configuration whose script is `vendor/bin/phpunit`. A configuration whose folder has no tests of its runner says so
when it is saved and when it is run.

System packages: `python3-gi`, `python3-gi-cairo` (`python3-gobject-cairo` on openSUSE),
`gir1.2-gtk-4.0`; the icons are our own (no icon theme of the system is needed). The integration tests use `gdb`, `gcc`, and
`php-cli` with `php-xdebug` when installed; otherwise they are skipped.

## Open items

- The `.rpm` package is built with rpmbuild and its frame starts from the extracted tree; it has not been
  installed on openSUSE yet. The startup error with a folder stored in a Howl session is fixed in the Howl sources; a
  package built before that fix shows it, so the package must be built again.
- The unit test runners for PHPUnit, CasperJS and PhantomJS are checked here with stand-in programs (the tools are not
  installed); Maven and Gradle are detected but not run here (they need the network for their dependencies).
- KDevelop: the launch configurations of a project file and the projects of the sessions are imported. KDevelop's
  `kdeveloprc` (window layout only) is not, because ogmkdev has no setting for it.
- Staging: the Podman client was run against a real Podman 4.9.3 API service (rootless, on this computer's socket) and is tested
  against a fake service that answers with the same shapes (`tests/fake_podman.py`). The ssh tunnel is tested with a stand-in for
  `ssh` (it links the sockets and writes down how it was called), not against an ssh server; the pods of a Podman older than 4.0 and
  a service behind TLS are not known. The tool starts and stops; it does not build, push or deploy to the machines.
- A crash with SIGABRT (seen once, not reproduced) is not explained yet.
