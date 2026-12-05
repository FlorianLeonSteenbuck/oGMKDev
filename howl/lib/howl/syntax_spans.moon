-- The syntax colours that the frame computes in Python (ogmkdev/syntax.py): spans in the byte offsets of a buffer, as
-- the lexers of the modes give their styling. A span is { start: first byte, stop: byte after the last, style: name },
-- start 1-based. The spans are in order and do not overlap.

{:max, :min, :floor} = math

-- the spans of rows "start<TAB>stop<TAB>style", one per line (src/embed.c howl_syntax); other rows are left out
parse_rows = (rows) ->
  spans = {}
  for row in (rows or '')\gmatch '[^\n]+'
    first, stop, style = row\match '^(%d+)\t(%d+)\t(%S+)$'
    spans[#spans + 1] = {start: tonumber(first), stop: tonumber(stop), :style} if first
  spans

-- the styling of a text that starts at the byte offset chunk_start and is length bytes long: the triples a lexer
-- returns, (start, style, stop) with offsets from 1 in the text and stop after the last byte (see aullar's styling)
triples_for = (spans, chunk_start, length) ->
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
-- of the new text. The spans are changed in place.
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
      kept += 1
      spans[kept] = span

  for index = #spans, kept + 1, -1
    spans[index] = nil
  spans

{:parse_rows, :triples_for, :edited}
