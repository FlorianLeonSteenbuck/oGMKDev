-- Copyright 2024 oGMKDev
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

-- The code templates of a file among the completions that are offered while typing. The templates whose trigger begins with
-- the word before the cursor come first, ahead of the words of the other completers: typing "fn" offers the template "fn",
-- with its description, and not first the word "DEFINE" that has an f and an n in it. Accepting one puts the whole template
-- in place of the word, with its places (howl.editing.templates.insert), as Ctrl+Space does from its own list.
--
-- A completion is {trigger, description, completion: trigger, template: template, insert: function}. The two cells are the
-- columns of the list. `insert` makes the completion put itself in: howl.Completer.accept calls it with the editor and with
-- where the word starts and ends, instead of replacing the word by the text of `completion`.
--
-- The templates are those of the mode at the cursor (howl.editing.templates.for_buffer): in a part of a file in another
-- language (the text of a PHP heredoc named SQL) the completions are the templates of that language, and a configured
-- template belongs to the language of the file.
--
-- Typing offers fewer than Ctrl+Space does, because nobody asked for them: a name after a member access (a.fn, $a->fn, A::fn),
-- after a $ (a variable) or after a \ (a name in a namespace) is no word for a template, so none is offered there.

-- what a name that is no word for a template stands behind
MEMBER_OF = {'%.$', '%->$', '::$', '%$$', '\\$'}

item_for = (template) ->
  {
    template.trigger
    template.description or ''
    completion: template.trigger
    :template
    insert: (editor, start, stop) -> howl.editing.templates.insert editor, template, start, stop
  }

behind_member = (context, trigger) ->
  before = context.prefix
  head = before\sub 1, #before - #trigger
  for pattern in *MEMBER_OF
    return true if head\match pattern
  false

complete = (context) =>
  templates = howl.editing.templates
  -- the word that is completed has to be the trigger itself
  trigger = templates.trigger_in context
  return nil unless trigger and trigger == context.word_prefix
  return nil if behind_member context, trigger
  found = templates.matching @list, trigger
  return nil if #found == 0
  [item_for template for template in *found]

howl.completion.register name: 'templates', factory: (buffer, context) ->
  return nil if buffer.read_only
  list = howl.editing.templates.for_buffer buffer, context.pos
  return nil unless list and #list > 0
  {:list, :complete}
