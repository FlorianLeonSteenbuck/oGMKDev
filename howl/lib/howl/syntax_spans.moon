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

{:parse_rows, :triples_for}
