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

  describe 'edited', ->
    -- "let x = 'ab';" again: "let" is bytes 1 to 3 (stop 4), the string is bytes 9 to 12 (stop 13)
    summary = (spans) -> ["#{span.start}-#{span.stop}:#{span.style}" for span in *spans]

    it 'moves the spans after an insert', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 5, 2, 0
      assert.same {'1-4:keyword', '11-15:string'}, summary spans

    it 'leaves the spans before an insert where they are', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 14, 3, 0
      assert.same {'1-4:keyword', '9-13:string'}, summary spans

    it 'grows a span that the insert is inside of', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 11, 2, 0
      assert.same {'1-4:keyword', '9-15:string'}, summary spans

    it 'lets text put in at the end of a span continue it', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 4, 1, 0
      assert.same {'1-5:keyword', '10-14:string'}, summary spans

    it 'does not colour text put in at the start of a span', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 9, 1, 0
      assert.same {'1-4:keyword', '10-14:string'}, summary spans

    it 'moves the spans after a delete back', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 5, 0, 2
      assert.same {'1-4:keyword', '7-11:string'}, summary spans

    it 'shrinks a span that the delete is inside of', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 10, 0, 2
      assert.same {'1-4:keyword', '9-11:string'}, summary spans

    it 'cuts a span that the delete reaches into', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 2, 0, 4
      assert.same {'1-2:keyword', '5-9:string'}, summary spans

    it 'drops a span that is deleted completely', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 9, 0, 4
      assert.same {'1-4:keyword'}, summary spans

    it 'does what a replace does: first the delete, then the insert', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 9, 0, 4
      syntax_spans.edited spans, 9, 3, 0
      assert.same {'1-4:keyword'}, summary spans

    it 'changes nothing without an edit or without spans', ->
      assert.same {}, syntax_spans.edited {}, 3, 2, 0
      spans = spans_for_text!
      syntax_spans.edited spans, 3, 0, 0
      assert.same {'1-4:keyword', '9-13:string'}, summary spans

    it 'keeps the styling of a chunk right after an edit', ->
      spans = spans_for_text!
      syntax_spans.edited spans, 1, 2, 0 -- "  let x = 'ab';"
      assert.same {3, 'keyword', 6, 11, 'string', 15}, syntax_spans.triples_for spans, 1, 15
