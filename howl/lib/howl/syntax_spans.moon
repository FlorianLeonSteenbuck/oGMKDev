-- The syntax colours that the frame computes in Python (ogmkdev/syntax.py): spans in the byte offsets of a buffer, as
-- the lexers of the modes give their styling. A span is { start: first byte, stop: byte after the last, style: name },
-- start 1-based. The spans are in order and do not overlap.
--
-- A part of the text that is written in another language (the text of a PHP heredoc named SQL, see ogmkdev/injection.py) is
-- a span whose style is '@' and the name of the mode of that language ('@sql'). Howl does with it what its lexers do with a
-- text that they sub lex (lpeg_lexer's sub_lex): the part is lexed by the lexer of its mode, and its styling is a nested one,
-- marked "<mode>|embedded", so that buffer:mode_at tells the mode of a position inside it, and everything that Howl does by
-- the mode at a position (the completers, the comment syntax, the auto pairs, the word pattern, the configuration) follows
-- the language of the part. The rows that follow a part and lie inside it are its holes: the stretches that belong to the
-- language of the file (the PHP of an interpolation), with the styles of the file. They are read as the part's own, so they do
-- not overlap anything in the list of spans, and the part is lexed with them made 'x' (a name in their place) and styled in
-- the stretches between them.

{:max, :min, :floor} = math

PART = '@'

-- the spans of rows "start<TAB>stop<TAB>style", one per line (src/embed.c howl_syntax); other rows are left out
parse_rows = (rows) ->
  spans = {}
  part = nil -- the last part, which the rows inside it belong to as holes
  for row in (rows or '')\gmatch '[^\n]+'
    first, stop, style = row\match '^(%d+)\t(%d+)\t(%S+)$'
    if first
      span = {start: tonumber(first), stop: tonumber(stop), :style}
      if style\sub(1, 1) == PART and #style > 1
        span.mode = style\sub 2
        span.holes = {}
        part = span
        spans[#spans + 1] = span
      elseif part and span.start < part.stop
        part.holes[#part.holes + 1] = span
      else
        part = nil
        spans[#spans + 1] = span
  spans

-- where a nested styling ends: the offset after its last byte, with the styling's own start (aullar's get_sub_style_end)
sub_end = (start, styling) ->
  for i = #styling, 3, -3
    stop = styling[i]
    if type(stop) != 'string'
      return start + stop - 1
    found = sub_end start + styling[i - 2] - 1, styling[i - 1]
    return found if found

-- the triples of a lexer cut to the stretch from `lo` to `hi` (offsets of its text, `hi` after the last byte), made to
-- start at 1; a nested styling that the stretch cuts through is a plain embedded one
cut = (triples, lo, hi) ->
  cut_triples = {}
  for i = 1, #triples - 2, 3
    start, style, stop = triples[i], triples[i + 1], triples[i + 2]
    if type(style) == 'table'
      stop = sub_end start, style
      continue if not stop
      if start >= lo and stop <= hi
        cut_triples[#cut_triples + 1] = start - lo + 1
        cut_triples[#cut_triples + 1] = style
        cut_triples[#cut_triples + 1] = triples[i + 2]
        continue
      style = 'embedded'
    break if start >= hi
    first, last = max(start, lo), min(stop, hi)
    if last > first
      cut_triples[#cut_triples + 1] = first - lo + 1
      cut_triples[#cut_triples + 1] = style
      cut_triples[#cut_triples + 1] = last - lo + 1
  -- a nested styling is as long as its last triple: the part of the text that it is must be covered to its end, so a mark of
  -- no width is put there when the lexer styled less (what lpeg_lexer's sub lexing does for the same reason)
  width = hi - lo
  if #cut_triples == 0 or cut_triples[#cut_triples] != width + 1
    cut_triples[#cut_triples + 1] = width + 1
    cut_triples[#cut_triples + 1] = 'whitespace'
    cut_triples[#cut_triples + 1] = width + 1
  cut_triples

-- the lexer of a mode, nil when there is none (Howl's sub_lex of a mode that has no lexer leaves the text embedded)
mode_lexer = (name) ->
  m = require('howl.mode').by_name name
  m and m.lexer

-- the text of a part with its holes made 'x': what the lexer of the part's language reads, the PHP in its place a name
masked = (source, part) ->
  pieces = {}
  position = part.start
  for hole in *part.holes
    first, last = max(hole.start, position), min(hole.stop, part.stop)
    pieces[#pieces + 1] = source(position, first) if first > position
    pieces[#pieces + 1] = ('x')\rep(last - first) if last > first
    position = max position, last
  pieces[#pieces + 1] = source(position, part.stop) if part.stop > position
  table.concat pieces

-- what the lexer of a part's mode gives for its text (the whole part up to the end of the chunk, so that what comes before
-- the chunk is read too): the last answer is kept, since a chunk after another asks for the same part again
last_lexed = {}

lexed = (part, finish, source, lexer_for) ->
  lexer = lexer_for part.mode
  return nil unless lexer and source
  stop = min part.stop, finish
  sub_part = {start: part.start, stop: stop, holes: [hole for hole in *part.holes when hole.start < stop]}
  text = masked source, sub_part
  return last_lexed.triples if last_lexed.text == text and last_lexed.lexer == lexer
  triples = lexer text, nil, sub_lexing: true
  last_lexed.text, last_lexed.lexer, last_lexed.triples = text, lexer, triples
  triples

-- the styling of a part in the chunk that starts at chunk_start and ends at finish: for each stretch of its own language a
-- nested styling by the lexer of its mode, and the holes with their styles
part_triples = (triples, part, chunk_start, finish, source, lexer_for) ->
  inner = lexed part, finish, source, lexer_for
  position = part.start
  stretch = (lo, hi) ->
    lo, hi = max(lo, chunk_start), min(hi, finish)
    return unless hi > lo
    triples[#triples + 1] = lo - chunk_start + 1
    if inner
      triples[#triples + 1] = cut inner, lo - part.start + 1, hi - part.start + 1
      triples[#triples + 1] = "#{part.mode}|embedded"
    else
      triples[#triples + 1] = 'embedded'
      triples[#triples + 1] = hi - chunk_start + 1
  for hole in *part.holes
    stretch position, hole.start
    first, last = max(hole.start, chunk_start), min(hole.stop, finish)
    if last > first
      triples[#triples + 1] = first - chunk_start + 1
      triples[#triples + 1] = hole.style
      triples[#triples + 1] = last - chunk_start + 1
    position = max position, hole.stop
  stretch position, part.stop

-- the styling of a text that starts at the byte offset chunk_start and is length bytes long: the triples a lexer
-- returns, (start, style, stop) with offsets from 1 in the text and stop after the last byte (see aullar's styling).
-- source(first, stop) gives the bytes of the buffer from `first` to the byte before `stop`, which a part in another language is
-- lexed from; lexer_for(name) gives the lexer of a mode (Howl's modes by default)
triples_for = (spans, chunk_start, length, source, lexer_for = mode_lexer) ->
  finish = chunk_start + length
  -- the first span that ends after the text starts; the spans are in order, so their stops are too
  low, high = 1, #spans + 1
  while low < high
    middle = floor((low + high) / 2)
    if spans[middle].stop > chunk_start
      high = middle
    else
      low = middle + 1
  triples = {}
  index = low
  while index <= #spans and spans[index].start < finish
    span = spans[index]
    if span.mode
      part_triples triples, span, chunk_start, finish, source, lexer_for
    else
      first = max(span.start, chunk_start)
      last = min(span.stop, finish)
      if last > first
        triples[#triples + 1] = first - chunk_start + 1
        triples[#triples + 1] = span.style
        triples[#triples + 1] = last - chunk_start + 1
    index += 1
  triples

-- the spans after an edit of the text: `deleted` bytes taken out at offset, then `inserted` bytes put in there. The spans
-- after the edit move with the text, a span the edit is inside of grows or shrinks, a span that was deleted is gone, and
-- text put in at the end of a span continues it: a word that is typed keeps its colour until the frame sends the colours
-- of the new text. The holes of a part move with it. The spans are changed in place.
edited = (spans, offset, inserted, deleted) ->
  return spans if #spans == 0 or (inserted == 0 and deleted == 0)

  removed_to = offset + deleted
  -- where a byte position goes when the deleted bytes are gone
  moved = (position) ->
    return position if position <= offset
    return position - deleted if position >= removed_to
    offset

  kept = 0
  for span in *spans
    first, stop = moved(span.start), moved(span.stop)
    if stop > first
      if inserted > 0 and stop >= offset
        if first >= offset
          first += inserted
          stop += inserted
        else
          stop += inserted
      span.start, span.stop = first, stop
      edited span.holes, offset, inserted, deleted if span.holes
      kept += 1
      spans[kept] = span

  for index = #spans, kept + 1, -1
    spans[index] = nil
  spans

{:parse_rows, :triples_for, :edited, :mode_lexer}
