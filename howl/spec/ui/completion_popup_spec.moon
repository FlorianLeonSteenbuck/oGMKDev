-- Copyright 2012-2015 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

import Buffer from howl
import Editor, CompletionPopup, highlight from howl.ui

describe 'CompletionPopup', ->
  context 'resource management', ->
    editor = Editor Buffer!

    it 'popups are collected as they should', ->
      o = CompletionPopup editor
      list = setmetatable {o}, __mode: 'v'
      o\release!
      o = nil
      collectgarbage!
      assert.is_true list[1] == nil, 'Object still lives'

  context 'with an asynchronous completer', ->
    local editor, buffer, popup, completions, notify

    before_each ->
      completions = {}
      buffer = Buffer word_pattern: r'\\w+'
      buffer.completers = {
        (_, _, on_update) ->
          notify = on_update
          complete: -> completions
      }
      editor = Editor buffer
      editor.show_completion_popup = spy.new ->
      popup = CompletionPopup editor
      buffer.text = 'foo ba'
      editor.cursor.pos = 7
      popup\complete!

    after_each -> popup\release!

    it 'asks the editor to show the popup when late completions arrive', ->
      assert.is_true popup.empty
      completions = { 'bar' }
      notify!
      assert.same { 'bar' }, popup.items
      assert.spy(editor.show_completion_popup).was_called(1)

    it 'does not show the popup if the late completions are empty', ->
      notify!
      assert.spy(editor.show_completion_popup).was_not_called!

    it 'ignores updates for a previous completion session', ->
      old_notify = notify
      popup\close!
      popup\complete!
      completions = { 'bar' }
      old_notify!
      assert.spy(editor.show_completion_popup).was_not_called!

    it 'ignores updates once the cursor has left the completed word', ->
      editor.cursor.pos = 4
      completions = { 'bar' }
      notify!
      assert.spy(editor.show_completion_popup).was_not_called!

    it 'does not flair the text of the selected completion as menus do', ->
      completions = { 'bar' }
      notify!
      assert.not_includes highlight.at_pos(popup.list.buffer, 1), 'menu_selection'

  context 'with completions that have a description', ->
    local editor, buffer, popup, inserted

    before_each ->
      inserted = {}
      buffer = Buffer word_pattern: r'\\w+'
      buffer.completers = {
        -> complete: -> {
          {'fn', 'arrow function', completion: 'fn', insert: (e, start, stop) -> inserted = {e, start, stop}}
          'fnord'
        }
      }
      editor = Editor buffer
      popup = CompletionPopup editor
      buffer.text = 'x fn'
      editor.cursor.pos = 5
      popup\complete!

    after_each -> popup\release!

    it 'shows the description in a second column, styled as a comment', ->
      columns = popup.list.columns
      assert.equal 2, #columns
      assert.equal 'comment', columns[2].style

    it 'shows the description beside the text of its completion', ->
      popup\refresh!
      assert.matches '^fn%s+arrow function', popup.list.buffer.lines[1].text

    it 'calls the insert function of an accepted completion with the editor and the word', ->
      popup\_on_completed popup.items[1]
      assert.equal editor, inserted[1]
      assert.equal 3, inserted[2]
      assert.equal 4, inserted[3]
      assert.equal 'x fn', buffer.text, 'the word is left to the completion that puts itself in'

    it 'replaces the word by the text of a completion that does not put itself in', ->
      popup\_on_completed popup.items[2]
      assert.equal 'x fnord', buffer.text

  context 'with completions that have no description', ->
    it 'shows the text in one column', ->
      buffer = Buffer word_pattern: r'\\w+'
      buffer.completers = { -> complete: -> { 'fnord', 'fnurd' } }
      editor = Editor buffer
      popup = CompletionPopup editor
      buffer.text = 'fn'
      editor.cursor.pos = 3
      popup\complete!
      assert.equal 1, #popup.list.columns
      popup\release!
