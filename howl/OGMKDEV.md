# Howl in oGMKDev

This directory is a copy of the Howl editor source (https://github.com/howl-editor/howl, commit
`3fc0227`, MIT license, see `LICENSE.md`) with the changes below. The oGMKDev editor window is this
Howl window: one editor view per instance, started with the files on the command line. Build it with
`packaging/build-howl.sh`.

## What oGMKDev changes compared to upstream

- **One instance per start, files handed over.** Starting `howl file` while Howl already runs hands the
  file to the running instance (`lib/howl/application.moon`, `lib/howl/init.lua`). `--new-instance` starts
  a separate instance, which opens its own window. `file:line` and `file:line:col` work as upstream.
- **No project management.** `lib/howl/project.moon` is reduced to the folder that contains a file (the
  home folder for files without one). There are no open projects, project roots, environment files or
  project commands. The commands `project-open`, `project-switch-buffer`, `project-exec`,
  `project-build`, `project-file-search` and `project-file-search-list` are removed, and so are their keys.
- **No splits and no window commands.** The `view-*` commands (left, right, up, down, wraparound,
  or-create, new, close, next) and `window-toggle-fullscreen` / `window-toggle-maximized` are removed,
  together with their keys (`lib/howl/commands/ui_commands.moon`, `lib/howl/keymap.moon`).
- **No command line, no prompts.** The command panel at the bottom of the editor is gone from the whole editor: the
  panel (`lib/howl/ui/command_panel.moon`) and its views (console, explorer, search, notification, help context), the
  interactions built on them (`howl.interact`, `lib/howl/interactions/`) and the explorers (`lib/howl/explorers/`) are
  deleted, and so is every key that opened one (`ctrl_f`, `ctrl_r`, `ctrl_g`, `ctrl_h`, `ctrl_b`, `ctrl_o`,
  `ctrl_shift_o`, `ctrl_shift_r`, `ctrl_shift_v`, `alt_s`, `alt_g`, `alt_<`, `alt_x`, the vi bundle's `:`, and the
  macOS `meta_` ones). The frame builds no bar in its place, neither for searching nor for commands. It asks only what it
  must, in native dialogs: the Open dialog (Ctrl+O), Save As, and a question before a file that changed on disk is
  overwritten (Ctrl+S). Searching in a file goes by the word at the cursor (Ctrl+. and Ctrl+,) and by multiple carets
  (Ctrl+Alt+J); the project has its own search (Ctrl+Shift+F).
  - A command is run by its name and the text it needs, `howl.command.run 'cursor-goto-line 42'`; nothing is asked. A
    command that takes input has an `input` function that turns that text into the arguments of its handler (returning
    nothing refuses the text). One without gets no text. A name that does not exist is logged as an error.
  - Commands that take text now: `open <path>`, `cursor-goto-line <line[:column]>`, `buffer-search-forward <text>`,
    `buffer-search-backward <text>`, `buffer-search-word-forward|backward [word]` (the word at the cursor without
    text; Ctrl+. and Ctrl+, run them), `buffer-mode <mode>`, `exec <command>`, `editor-replace-exec <command>`,
    `bundle-load|unload|reload <name>`, `describe-signal <name>`.
  - Commands that only existed to prompt are removed: `run`, `switch-buffer`, `set`, `buffer-grep`,
    `buffer-grep-regex`, `buffer-grep-exact`, `buffer-structure`, `navigate-go-to`, `open-recent`, `editor-paste..`,
    `buffer-replace`, `buffer-replace-regex`, `folder-search` and `folder-search-list`. `cursor-goto-inspection` goes to
    the next inspection instead of listing them.
  - What used to ask a yes/no question now refuses and logs why: `save` does not overwrite a file that changed on
    disk (`save-overwrite` does; the frame asks first), `buffer-close` and `quit` leave buffers with unsaved changes
    alone (`quit-without-save` quits anyway), a missing folder is created when saving. `buffer-reload` discards
    unsaved changes.
- **No status line.** The bottom status line (`Howl ready.`, cursor position) is not added to the window
  (`lib/howl/ui/window.moon`).
- Goto definition and goto reference fall back to a message instead of the removed project search
  (`lib/howl/commands/edit_commands.moon`).

## Bundle `ogmkdev` (bundles/ogmkdev)

- **TODOs in comments.** Words from `ogmkdev_todo_keywords` (default `FIXME:1,XXX:2,HACK:2,TODO:3,NOTE:5`,
  the number is the priority, 1 the most urgent) are highlighted when they are inside a comment, using the
  lexer's comment style. Each keyword has a style of its own, set in Settings > Colors > TODO (text and background
  colour, bold, italic, underline, strikethrough); the other keywords share the standard style. The marks are named
  by kind: `todo` for the standard style, `todo-fixme` for FIXME and so on, and `howl_todo_styles` hands the styles
  to Howl. `ogmkdev_todo_highlight = off` turns the highlight off. The highlight follows the edits: changed buffers are rescanned once a second.
- **TODO overview.** Ctrl+Alt+T lists the TODOs of all open buffers, sorted by priority, file and line;
  Enter jumps to the line.
- **Custom highlighting.** `ogmkdev_highlights` in the Howl configuration takes `text=#colour` pairs
  separated by `;`, e.g. `console.log=#ffb86c;DEPRECATED=#ff5555`. Every occurrence of the text is
  highlighted in every buffer; changes are picked up within a second. The text is matched literally, not as a regex.

## Multiple carets (lib/howl/ui/editor.moon)

- The editor's cursor and selection are the primary caret; the other carets live in the view (`@view\extra_carets!`).
  `_all_carets` lists all of them in text order, and a selection counts by its end (`selection.end_pos`), so a selected
  range (Select All, a mouse selection) splits and extends from where it ends.
- With extra carets the keys go through `_multi_key_press` (Backspace, Delete, Return, Tab, the arrows, Home, End, Escape)
  and typed text (the input method commit) is inserted at every caret; one undo takes back one edit at all carets.
  The commands `editor-delete-back` and `editor-delete-forward` act at every caret too.
- Commands: `editor-select-next-occurrence`, `editor-select-all-occurrences`, `editor-add-caret-above`,
  `editor-add-caret-below`, `editor-split-selection-into-lines`, `editor-toggle-column-mode` (keys: Ctrl+Alt+J,
  Ctrl+Shift+Alt+J, Ctrl+Alt+Up, Ctrl+Alt+Down, Shift+Alt+I). Select All does not move the cursor (the scroll position
  stays), which is why the commands read the selection and not the cursor.
- `HOWL_EMBED_STATUS` (`lib/howl/application.moon`) answers a tab-separated line for the frame: path, `line:column`, mode,
  state, number of carets, and `column` while column mode is on. The frame shows the last two in its status line.

## Cursor shape (lib/aullar/cursor.moon)

- The cursor has three styles, `line`, `block` and `underline` (`cursor.style`, the Howl variable `cursor_style`, the aullar
  option `cursor_style`). Each style has two flairs, one while the editor has the focus and one without it: `cursor`,
  `block_cursor`, `underline_cursor` and `inactive_cursor`, `inactive_block_cursor`, `inactive_underline_cursor`. The editor
  without the focus keeps the shape (the old red outline box for every shape is gone); the extra carets of a multiple selection
  are drawn with the flair of the cursor, and a change of the style or of the focus draws the lines of all carets again.
- A theme defines the flairs as CSS (`flair.block_cursor { shape: rectangle; background-color: ...; color: ...; }`); the frame's
  Howl theme (`ogmkdev/frame/theme.py`) does, from its palette. Without a theme the defaults of `cursor.moon` apply.
- `HOWL_EMBED_API.cursor_style` (called by the frame's `HowlEditors.cursor_style`) sets the style and the blink interval from
  `ogmkdev_cursor_style` and `ogmkdev_cursor_blink`, and answers what holds now as `style<TAB>interval`.

## Howl as a library (libhowl.so)

`src/embed.c` builds Howl into `libhowl.so`. A GTK 4 program loads it and gives it a container
(a `GtkBox` of its own layout); Howl's editor content is moved into that box as a GTK widget, in the
same process. The window Howl creates for the content is hidden. `howl_embed(container, app_root, file)`
starts it; `Application:embed` in `lib/howl/application.moon` does the work on the Lua side.
`tools/howl_frame_demo.py` shows it in a GTK 4 Python window.

Every further call adds another editor (its own window, hidden, content moved into the next container),
so several editors sit side by side in one GTK window. Limits so far: the keyboard goes to the editor
through the window's focus controller, and there is no way to close an editor yet.

## Known gaps

- The Language Server Protocol parts of Howl are still there; oGMKDev does not use them.
- The TODO overview covers the open buffers only, not the files of a folder.
