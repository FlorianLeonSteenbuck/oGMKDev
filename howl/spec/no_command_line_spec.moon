-- Copyright 2026 The oGMKDev Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

-- ogmkdev: Howl has no command line here: no panel at the bottom of the editor, no prompt, no list to pick from. What
-- needed an answer is given as the text of the command, or is the frame's business (it has native dialogs).

import app, command, keymap, Buffer, mode from howl
import Editor, Window from howl.ui

-- the commands of the application (a spec loads only what it asks for)
require 'howl.commands.file_commands'
require 'howl.commands.app_commands'
require 'howl.commands.edit_commands'
require 'howl.commands.ui_commands'
require 'howl.inspect'

removed_modules = {
  'howl.ui.command_panel', 'howl.ui.console_view', 'howl.ui.explorer_view', 'howl.ui.search_view'
  'howl.ui.notification_widget', 'howl.ui.help_context', 'howl.interact', 'howl.interactions.select'
  'howl.interactions.file_selection', 'howl.interactions.text_entry', 'howl.explorers.directory_explorer'
}

-- commands that existed only to ask something
prompting_commands = {
  'run', 'switch-buffer', 'set', 'buffer-grep', 'buffer-grep-regex', 'buffer-grep-exact', 'buffer-structure'
  'navigate-go-to', 'open-recent', 'editor-paste..', 'buffer-replace', 'buffer-replace-regex', 'folder-search'
  'folder-search-list'
}

-- the keys that opened the command line
removed_editor_keys = {
  'ctrl_b', 'ctrl_f', 'ctrl_r', 'ctrl_g', 'ctrl_h', 'ctrl_shift_v', 'alt_s', 'alt_g', 'alt_<'
}
removed_global_keys = {'ctrl_o', 'ctrl_shift_o', 'ctrl_shift_r'}

describe 'Howl without a command line', ->
  describe 'the window', ->
    it 'has no command panel', ->
      window = Window!
      assert.is_nil window.command_panel

    it 'holds the editor grid and the widgets, and nothing under them', ->
      window = Window!
      assert.equal 2, #window.box.children

  it 'no longer has the modules of the command line', ->
    for name in *removed_modules
      status = pcall require, name
      assert.is_false status, name

  it 'has no command panel in howl.ui', ->
    assert.is_false (pcall -> howl.ui.CommandPanel)

  it 'has no command that only exists to ask something', ->
    for name in *prompting_commands
      assert.is_nil command.get(name), name

  describe 'the keymap', ->
    bound = {}

    collect = (map) ->
      for key, handler in pairs map
        if type(handler) == 'string'
          bound[key] = handler
        elseif type(handler) == 'table'
          collect handler

    collect keymap

    it 'does not open a command line with any key', ->
      for key in *removed_editor_keys
        assert.is_nil keymap.editor[key], key
      for key in *removed_global_keys
        assert.is_nil keymap[key], key

    it 'does not open one with a macOS key either', ->
      osx = keymap.for_os.osx
      for key in *{'meta_b', 'meta_f', 'meta_r', 'meta_g', 'meta_h', 'meta_shift_v', 'meta_<', 'ctrl_shift_s', 'ctrl_g'}
        assert.is_nil osx.editor[key], key
      for key in *{'meta_o', 'meta_shift_o'}
        assert.is_nil osx[key], key

    it 'binds no key to a command that needs text, except the word searches (they take the word at the cursor)', ->
      allowed = {'buffer-search-word-forward': true, 'buffer-search-word-backward': true}
      for key, name in pairs bound
        cmd = command.get name
        continue unless cmd
        assert.is_nil cmd.input, "#{key} -> #{name}" unless allowed[name]

  describe 'running a command', ->
    local buffer, editor, saved_editor, saved_window

    before_each ->
      saved_editor, saved_window = app.editor, app.window
      app.window = Window!
      buffer = Buffer mode.by_name 'default'
      buffer.text = 'one two\nthree one\nfour'
      editor = Editor buffer
      app.editor = editor
      howl.log.clear!

    after_each ->
      app.editor, app.window = saved_editor, saved_window

    describe 'cursor-goto-line', ->
      it 'goes to a line', ->
        command.run 'cursor-goto-line 2'
        assert.equal 2, editor.cursor.line
        assert.equal 1, editor.cursor.column

      it 'goes to a line and column', ->
        command.run 'cursor-goto-line 2:5'
        assert.equal 2, editor.cursor.line
        assert.equal 5, editor.cursor.column

      it 'stops at the last line for a line that is not there', ->
        command.run 'cursor-goto-line 99'
        assert.equal 3, editor.cursor.line

      it 'does nothing for text that is no line number', ->
        command.run 'cursor-goto-line abc'
        assert.equal 1, editor.cursor.line

    describe 'buffer-search-forward and buffer-search-backward', ->
      it 'jump to the next match of the given text', ->
        command.run 'buffer-search-forward thr'
        assert.equal 2, editor.cursor.line
        assert.equal 1, editor.cursor.column

      it 'jump to the previous match of the given text', ->
        editor.cursor.pos = #buffer
        command.run 'buffer-search-backward one'
        assert.equal 2, editor.cursor.line
        assert.equal 7, editor.cursor.column

      it 'log an error and stay where they are when the text is not found', ->
        command.run 'buffer-search-forward zzz'
        assert.equal 1, editor.cursor.line
        assert.not_nil howl.log.last_error

      it 'do nothing without text', ->
        command.run 'buffer-search-forward'
        assert.equal 1, editor.cursor.pos

    describe 'buffer-search-word-forward', ->
      it 'jumps to the next occurrence of the word at the cursor', ->
        command.run 'buffer-search-word-forward'
        assert.equal 15, editor.cursor.pos

    describe 'open', ->
      it 'takes a path, which is relative to the folder of the buffer', ->
        with_tmpdir (dir) ->
          file = dir\join 'a.txt'
          file.contents = 'x'
          buffer.file = dir\join 'b.txt'
          opened = command.get('open').input text: 'a.txt'
          assert.equal file.path, opened.path

      it 'does nothing without a path', ->
        assert.is_nil command.get('open').input text: ''

    describe 'save', ->
      it 'does not overwrite a file that changed on disk', ->
        with_tmpdir (dir) ->
          file = dir\join 'a.txt'
          file.contents = 'on disk'
          buffer.file = file
          buffer.text = 'mine'
          buffer.sync_etag = 'an older etag'
          command.run 'save'
          assert.equal 'on disk', file.contents
          assert.equal 'warning', howl.log.entries[#howl.log.entries].level

      it 'save-overwrite saves it anyway', ->
        with_tmpdir (dir) ->
          file = dir\join 'a.txt'
          file.contents = 'on disk'
          buffer.file = file
          buffer.text = 'mine'
          buffer.sync_etag = 'an older etag'
          command.run 'save-overwrite'
          assert.equal 'mine', file.contents.stripped

      it 'makes a folder that is missing', ->
        with_tmpdir (dir) ->
          file = dir\join('new', 'deeper', 'a.txt')
          buffer.file = file
          buffer.text = 'mine'
          command.run 'save'
          assert.equal 'mine', file.contents.stripped

    describe 'cursor-goto-inspection', ->
      it 'says so when the buffer has no inspections', ->
        command.run 'cursor-goto-inspection'
        assert.equal 'info', howl.log.entries[#howl.log.entries].level

    it 'refuses text for a command that takes none', ->
      command.run 'navigate-back extra'
      assert.not_nil howl.log.last_error
