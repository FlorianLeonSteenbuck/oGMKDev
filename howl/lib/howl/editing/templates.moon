-- Code templates. Ctrl+Space shows the templates of the file whose trigger begins with the word before the cursor: a
-- list, and beside it a big box with the whole template of the selected one (howl.ui.TemplatePopup). Tab, Enter or a
-- second Ctrl+Space put it in; when no template begins with the word, Ctrl+Space starts completion, as before. The
-- templates are among the completions that are offered while typing as well, ahead of the words of the buffer
-- (howl.completion.template_completer).
--
-- The frame sends the templates of each file through HOWL_EMBED_TEMPLATES (application.moon): the built-in
-- templates of its language and dialect, then the EditorConfig ones (ogmkdev/templates.py). A row is
-- "trigger<TAB>body" or "trigger<TAB>body<TAB>description"; in the body and the description a backslash, a line
-- break and a tab are written as \\, \n and \t.
--
-- A file can hold parts in other languages (the text of a PHP heredoc named SQL, see howl.syntax_spans): a row "@sql" ends
-- the templates of the language before it and begins those of the mode sql. The templates that Ctrl+Space offers are those
-- of the mode at the cursor (buffer:mode_at), so the language of the part has its own, and the language of the file has
-- none inside it.
--
-- In a body, ${name:default} is a place with its default text, ${name} is a place of the same name that shows the
-- default of another place of that name, or its own name when there is none, $0 is where the cursor goes at the end,
-- and everything else is text. Once the template is in, its first place is selected, Tab goes to the next one, and
-- places of the same name are edited together (howl.editing.template_session).

import File from howl.io
{:TemplateSession} = require 'howl.editing.template_session'

by_path = {}

ESCAPES = {n: '\n', t: '\t'}

decode = (c) -> ESCAPES[c] or (c == '\\' and '\\') or '\\' .. c

unescape = (text) -> (text\gsub('\\(.)', decode))

-- the templates of the rows, as a list of {trigger: ..., body: ..., description: ...}; a template without a
-- description has no such field
parse = (rows) ->
  list = {}
  for line in rows\gmatch '[^\n]+'
    trigger, body, description = line\match '^([^\t]+)\t([^\t]*)\t?(.*)$'
    if trigger
      template = {:trigger, body: unescape(body)}
      template.description = unescape(description) if description != ''
      list[#list + 1] = template
  list

-- the templates of a file as sets: those of its own language ({own: list}) and those of each mode that the rows name with a
-- row "@mode" ({modes: {name: list}})
parse_sets = (rows) ->
  sets = {own: {}, modes: {}}
  lines, mode = {}, nil -- the rows of the set that is read, and its mode (nil for the language of the file)
  close = ->
    list = parse table.concat(lines, '\n')
    if mode
      sets.modes[mode] = list
    else
      sets.own = list
    lines = {}
  for line in rows\gmatch '[^\n]+'
    header = line\match '^@([%w_%-]+)$'
    if header
      close!
      mode = header
    else
      lines[#lines + 1] = line
  close!
  sets

-- the default of each name that has one in the body: the first of its places that says one
defaults_of = (body) ->
  defaults = {}
  for name, default in body\gmatch '%$%{([A-Za-z_][A-Za-z0-9_]*):([^}]*)}'
    defaults[name] = default if defaults[name] == nil
  defaults

-- the text of a body with its defaults in place, the offset of the cursor in characters, and the places: a list of
-- {name, start, stop}, the offsets in characters from the start of the text (the stop is not part of the place)
expand = (body) ->
  defaults = defaults_of body
  pieces = {}
  length = 0
  cursor = nil
  fields = {}
  add = (text) ->
    pieces[#pieces + 1] = text
    length += text.ulen

  place = (name, text) ->
    fields[#fields + 1] = {:name, start: length, stop: length + text.ulen}
    add text

  pos = 1
  while true
    start = body\find('$', pos, true)
    unless start
      add(body\sub(pos))
      break
    add(body\sub(pos, start - 1))
    pos = start + 1
    if body\sub(pos, pos) == '0'
      cursor = length
      pos += 1
    else
      name = body\sub(pos, pos) == '{' and body\match('^[A-Za-z_][A-Za-z0-9_]*', pos + 1)
      if name
        after = pos + 1 + #name
        following = body\sub(after, after)
        close = following == ':' and body\find('}', after + 1, true)
        if following == '}'
          place(name, defaults[name] or body\sub(start, after))
          pos = after + 1
        elseif close
          place(name, body\sub(after + 1, close - 1))
          pos = close + 1
        else
          add('$')
      else
        add('$')
  return table.concat(pieces), cursor or length, fields

-- the trigger that ends at the position of a context: the letters, digits, '-' and '_' before it. It is no trigger when
-- the run goes on with a character outside ASCII (bytes of 128 or more) in front of it or after the position.
trigger_in = (context) ->
  before = context.prefix
  run = before\match '[%w_%-]+$'
  return nil unless run
  start = #before - #run
  return nil if start > 0 and before\byte(start) >= 128
  after = context.next_char or ''
  return nil if after != '' and (after\byte(1) >= 128 or after\match('^[%w_%-]'))
  run

-- the trigger that ends at the cursor
trigger_before = (editor) -> trigger_in editor.current_context

find = (list, trigger) ->
  for template in *list
    return template if template.trigger == trigger
  nil

-- the templates whose trigger begins with prefix: the shorter triggers first, the one that is the prefix itself on top
matching = (list, prefix) ->
  found = {}
  for i, template in ipairs list
    if template.trigger\sub(1, #prefix) == prefix
      found[#found + 1] = {template, i}
  table.sort found, (a, b) ->
    ta, tb = a[1].trigger, b[1].trigger
    return #ta < #tb if #ta != #tb
    return ta < tb if ta != tb
    a[2] < b[2]
  [item[1] for item in *found]

-- the whitespace that the line at a position starts with
indentation_at = (buffer, pos) ->
  line = buffer.lines\at_pos pos
  line and line.text\match('^[ \t]*') or ''

-- the text of an expansion with every line after the first one indented, and the cursor and the places moved with it
indented = (indent, text, cursor, fields) ->
  return text, cursor, fields if indent == '' or not text\find('\n', 1, true)
  width = indent.ulen
  shift = (offset) ->
    breaks = 0
    breaks += 1 for _ in text\usub(1, offset)\gmatch '\n'
    offset + width * breaks
  moved = [{name: f.name, start: shift(f.start), stop: shift(f.stop)} for f in *fields]
  (text\gsub('\n', '\n' .. indent)), shift(cursor), moved

-- puts the template in place of the characters from start to stop (both are part of it; none when stop is before start).
-- The lines after the first one are indented like the line that gets the template. When it has places, the first is
-- selected and a session of the places begins; else the cursor goes where $0 is.
insert = (editor, template, start, stop) ->
  buffer = editor.buffer
  text, cursor, fields = indented indentation_at(buffer, start), expand(template.body)
  buffer\as_one_undo ->
    buffer\delete(start, stop) if stop >= start
    buffer\insert(text, start)

  session = #fields > 0 and TemplateSession(editor, start, text, cursor, fields)
  unless session and session\begin!
    editor.template_session\finish! if editor.template_session
    editor.cursor.pos = start + cursor
  true

-- puts the template of the trigger before the cursor in; true when there was one. (Ctrl+Space shows the choice first:
-- see offer)
expand_at_cursor = (editor, list) ->
  buffer = editor.buffer
  return false if buffer.read_only or not editor.selection.empty
  trigger = trigger_before(editor)
  template = trigger and find(list, trigger)
  return false unless template
  stop = editor.cursor.pos - 1
  insert editor, template, stop - #trigger + 1, stop

-- shows the templates whose trigger begins with the word before the cursor, each with its whole text; true when it
-- did, and false when there is none (the word may be no trigger at all)
offer = (editor, list) ->
  buffer = editor.buffer
  return false if buffer.read_only or not editor.selection.empty
  prefix = trigger_before(editor)
  return false unless prefix
  found = matching list, prefix
  return false if #found == 0
  stop = editor.cursor.pos - 1
  start = stop - #prefix + 1
  -- the completion that is offered while typing lists these templates too (howl.completion.template_completer), without
  -- their whole text: this list takes its place
  completion_popup = editor.completion_popup
  completion_popup\close! if completion_popup and completion_popup.showing
  popup = howl.ui.TemplatePopup editor, found, (template) ->
    insert editor, template, start, stop
    true
  -- persistent: a modifier on its own (the Ctrl of a second Ctrl+Space) must not remove the popup; the popup closes itself
  -- on any other key that is not a character, and on what is typed
  editor\show_popup popup, position: start, persistent: true
  true

-- the templates sent for the file that a buffer shows, or nil: those of the mode at the position (the cursor when none is
-- given). A part of the file in another language has the templates of that language, and none when the frame sent none.
for_buffer = (buffer, pos) ->
  file = buffer.file
  sets = file and by_path[file.path]
  return nil unless sets
  here = pos and buffer\mode_at(pos)
  name = here and here.name
  return sets.own if not name or not buffer.mode or name == buffer.mode.name
  sets.modes[name] or {}

-- the templates of a file (src/embed.c howl_templates)
set_for_path = (path, rows) ->
  by_path[File(path).path] = parse_sets(rows)

howl.command.register
  name: 'editor-expand-or-complete'
  description: 'Shows the code templates that begin with the word before the cursor, or starts completion'
  -- commands are called without self: the focused editor is the application's
  handler: ->
    editor = howl.app.editor
    return unless editor
    list = for_buffer editor.buffer, editor.cursor.pos
    return if list and offer(editor, list)
    editor\complete!

return {
  :parse
  :parse_sets
  :expand
  :trigger_in
  :matching
  :insert
  :expand_at_cursor
  :offer
  :for_buffer
  :set_for_path
}
