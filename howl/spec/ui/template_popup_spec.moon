-- Copyright 2024 oGMKDev
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

import Buffer from howl
import Editor, TemplatePopup, highlight, style from howl.ui
import templates from howl.editing

describe 'TemplatePopup', ->
  local editor, popup, list

  rows = table.concat {
    'if\tif (${cond:true}) {\\n    $0\\n}\tA condition',
    'log\tlog($0)',
    'import\timport ${name} from "${path}"\tImports a module',
  }, '\n'

  open = (callback = (-> true), given = list) ->
    popup = TemplatePopup editor, given, callback
    popup

  before_each ->
    editor = Editor Buffer howl.mode.by_name 'default'
    list = templates.parse rows

  after_each ->
    popup\release! if popup and popup.popover
    popup = nil

  it 'needs an editor, templates and a callback', ->
    assert.raises 'editor', -> TemplatePopup nil, list, (->)
    assert.raises 'templates', -> TemplatePopup editor, nil, (->)
    assert.raises 'callback', -> TemplatePopup editor, list

  describe 'the list', ->
    it 'has a row for each template: its trigger and its description', ->
      open!
      lines = [l.text for l in *popup.list.buffer.lines]
      assert.match lines[1], '^if +A condition'
      assert.match lines[2], '^log'
      assert.match lines[3], '^import +Imports a module'

    it 'has the first template selected', ->
      open!
      assert.equal list[1], popup.selected

    it 'selects the next and the previous template', ->
      open!
      popup\select_next!
      assert.equal list[2], popup.selected
      popup\select_next!
      assert.equal list[3], popup.selected
      popup\select_prev!
      assert.equal list[2], popup.selected

    it 'marks the row that is selected with the flair of the list', ->
      open!
      buffer = popup.list.buffer
      popup\select_next!
      assert.not_includes highlight.at_pos(buffer, buffer.lines[1].start_pos), 'list_selection'
      assert.includes highlight.at_pos(buffer, buffer.lines[2].start_pos), 'list_selection'

    it 'does not flair the text of the selected row as menus do', ->
      open!
      buffer = popup.list.buffer
      assert.not_includes highlight.at_pos(buffer, buffer.lines[1].start_pos), 'menu_selection'

    it 'is empty without templates', ->
      open (->), {}
      assert.is_true popup.empty
      assert.is_nil popup.selected
      assert.equal '', popup.preview_text

  describe 'the preview', ->
    preview_buffer = -> popup.preview.buffer

    it 'shows the whole template of the selected one, with its defaults and a bar where the cursor goes', ->
      open!
      assert.equal 'if (true) {\n    │\n}', popup.preview_text

    it 'follows the selection', ->
      open!
      popup\select_next!
      assert.equal 'log(│)', popup.preview_text
      popup\select_prev!
      assert.equal 'if (true) {\n    │\n}', popup.preview_text

    it 'has no bar when the template does not say where the cursor goes', ->
      open!
      popup\select_next!
      popup\select_next!
      assert.equal 'import ${name} from "${path}"', popup.preview_text

    it 'gives the places of the template as offsets in its text', ->
      open!
      assert.same {{start: 4, stop: 8}}, popup.preview_places
      popup\select_next!
      popup\select_next!
      assert.same {{start: 7, stop: 14}, {start: 21, stop: 28}}, popup.preview_places

    it 'moves the places that come after the bar', ->
      other = templates.parse 'x\tf($0, ${a:one})'
      open (->), other
      assert.equal 'f(│, one)', popup.preview_text
      assert.same {{start: 5, stop: 8}}, popup.preview_places

    it 'outlines the places with the flair of the places in the editor', ->
      open!
      buffer = preview_buffer!
      assert.not_includes highlight.at_pos(buffer, 4), 'template_field'
      assert.includes highlight.at_pos(buffer, 5), 'template_field'
      assert.includes highlight.at_pos(buffer, 8), 'template_field'
      assert.not_includes highlight.at_pos(buffer, 9), 'template_field'

    it 'has only the outlines of the template that is selected', ->
      open!
      popup\select_next!
      buffer = preview_buffer!
      for pos = 1, buffer.length
        assert.not_includes highlight.at_pos(buffer, pos), 'template_field'

    it 'styles the bar of the cursor', ->
      open!
      assert.equal 'special', style.at_pos(preview_buffer!, 17)

    it 'shows each line of the template in its own row', ->
      open!
      assert.equal 3, popup.preview.visible_rows
      popup\select_next!
      assert.equal 1, popup.preview.visible_rows

    it 'ends a template of more than 24 lines with a line of dots', ->
      lines = ['line ' .. i for i = 1, 40]
      long = templates.parse 'long\t' .. table.concat(lines, '\\n')
      open (->), long
      shown = [l for l in (popup.preview_text .. '\n')\gmatch '([^\n]*)\n']
      assert.equal 24, #shown
      assert.equal 'line 23', shown[23]
      assert.equal '…', shown[24]

    it 'keeps a place of a long template that lies in the part that is shown', ->
      lines = {'${a:first}'}
      for _ = 1, 38
        lines[#lines + 1] = 'x'
      lines[#lines + 1] = '${b:last}'
      long = templates.parse 'long\t' .. table.concat(lines, '\\n')
      open (->), long
      assert.same {{start: 0, stop: 5}}, popup.preview_places

    it 'is as high as the list or the preview, whichever is higher', ->
      open!
      assert.is_true popup.height >= popup.list_widget.height
      assert.is_true popup.height >= popup.preview.height

  describe 'choosing', ->
    it 'passes the selected template to the callback', ->
      chosen = nil
      open (t) ->
        chosen = t
        true
      popup\select_next!
      popup\choose!
      assert.equal list[2], chosen

    it 'closes the popup when the callback returns true', ->
      open (-> true)
      spy.on popup, 'close'
      popup\choose!
      assert.spy(popup.close).was.called!

    it 'stays open when the callback does not return true', ->
      open (-> false)
      spy.on popup, 'close'
      popup\choose!
      assert.spy(popup.close).was_not.called!

    it 'chooses nothing without templates', ->
      called = false
      open (-> called = true), {}
      popup\choose!
      assert.is_false called

  describe 'the keys', ->
    local chosen

    before_each ->
      chosen = nil
      open (t) ->
        chosen = t
        true

    it 'Down and Up select another template', ->
      popup.keymap.down popup
      assert.equal list[2], popup.selected
      popup.keymap.up popup
      assert.equal list[1], popup.selected

    it 'Tab chooses the template', ->
      popup.keymap.tab popup
      assert.equal list[1], chosen

    it 'Enter chooses the template', ->
      popup.keymap['return'] popup
      assert.equal list[1], chosen

    it 'Ctrl+Space chooses the template', ->
      popup\select_next!
      popup.keymap.ctrl_space popup
      assert.equal list[2], chosen

  describe 'typing', ->
    before_each -> open!

    it 'closes the popup when text is put in', ->
      spy.on popup, 'close'
      popup\on_insert_at_cursor editor, {text: 'x'}
      assert.spy(popup.close).was.called!

    it 'closes the popup when text is taken out', ->
      spy.on popup, 'close'
      popup\on_delete_back editor, {text: 'x'}
      assert.spy(popup.close).was.called!

  context 'resource management', ->
    it 'popups are collected as they should', ->
      o = TemplatePopup editor, list, (->)
      refs = setmetatable {o}, __mode: 'v'
      o\release!
      o = nil
      collectgarbage!
      assert.is_nil refs[1]
