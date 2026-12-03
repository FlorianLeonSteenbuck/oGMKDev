-- The syntax spans of the frame's Python tokenizers: the rows as spans, and the styling of a chunk of text from them.
syntax_spans = require 'howl.syntax_spans'

-- the text "let x = 'ab';": "let" is bytes 1 to 3, the string "'ab'" is bytes 9 to 12
spans_for_text = ->
  syntax_spans.parse_rows "1\t4\tkeyword\n9\t13\tstring\n"

describe 'syntax spans', ->
  it 'reads the rows of the frame in order', ->
    spans = spans_for_text!
    assert.equal 2, #spans
    assert.equal 'keyword', spans[1].style
    assert.equal 1, spans[1].start
    assert.equal 4, spans[1].stop
    assert.equal 9, spans[2].start

  it 'leaves out the empty and the malformed rows', ->
    assert.equal 0, #syntax_spans.parse_rows ''
    assert.equal 0, #syntax_spans.parse_rows nil
    assert.equal 0, #syntax_spans.parse_rows 'x\ty\tz'
    assert.equal 1, #syntax_spans.parse_rows "1\t4\tkeyword\nnot a row"

  it 'gives the styling of a whole text as the lexers do', ->
    triples = syntax_spans.triples_for spans_for_text!, 1, 13
    assert.same {1, 'keyword', 4, 9, 'string', 13}, triples

  it 'cuts the spans to a chunk that starts in the middle of them', ->
    -- the chunk "t x = 'a" starts at byte 3 and is 8 bytes long
    triples = syntax_spans.triples_for spans_for_text!, 3, 8
    assert.same {1, 'keyword', 2, 7, 'string', 9}, triples

  it 'gives the styling of a chunk inside one span', ->
    triples = syntax_spans.triples_for spans_for_text!, 10, 2
    assert.same {1, 'string', 3}, triples

  it 'gives nothing for a chunk between or after the spans', ->
    assert.same {}, syntax_spans.triples_for spans_for_text!, 5, 3
    assert.same {}, syntax_spans.triples_for spans_for_text!, 20, 5

  it 'gives nothing when there are no spans yet', ->
    assert.same {}, syntax_spans.triples_for {}, 1, 13
