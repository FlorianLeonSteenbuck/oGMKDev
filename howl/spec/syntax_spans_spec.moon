-- The syntax spans of the frame's Python tokenizers: the rows as spans, and the styling of a chunk of text from them.
import Buffer from howl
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

-- a part of the text that is written in another language (the text of a PHP heredoc named SQL)
describe 'syntax spans of a part in another language', ->
  -- "x = <<<SQL\nSELECT {$a} 1\nSQL;": the part is bytes 12 to 25, the hole {$a} is bytes 19 to 23
  text = "x = <<<SQL\nSELECT {$a} 1\nSQL;"
  rows = "1\t2\tvariable\n12\t26\t@sql\n19\t23\tvariable\n26\t29\tconstant\n"
  source = (first, stop) -> text\sub first, stop - 1

  -- a lexer that tells what it was given: the keyword SELECT and the number 1 of the text it reads
  reading = {}
  lexer_for = (name) ->
    return nil if name != 'sql'
    (given) ->
      reading[#reading + 1] = given
      triples = {}
      select_at = given\find 'SELECT', 1, true
      if select_at
        triples[#triples + 1] = select_at
        triples[#triples + 1] = 'keyword'
        triples[#triples + 1] = select_at + 6
      one_at = given\find '1', 1, true
      if one_at
        triples[#triples + 1] = one_at
        triples[#triples + 1] = 'number'
        triples[#triples + 1] = one_at + 1
      triples

  before_each -> reading = {}

  it 'reads the part, with the rows inside it as its holes', ->
    spans = syntax_spans.parse_rows rows
    assert.equal 3, #spans
    assert.equal 'sql', spans[2].mode
    assert.equal '@sql', spans[2].style
    assert.equal 12, spans[2].start
    assert.equal 26, spans[2].stop
    assert.equal 1, #spans[2].holes
    assert.equal 19, spans[2].holes[1].start
    assert.equal 'variable', spans[2].holes[1].style
    assert.is_nil spans[1].mode
    assert.equal 'constant', spans[3].style

  it 'styles the stretches between the holes with the lexer of the mode, and the holes as the file', ->
    spans = syntax_spans.parse_rows rows
    triples = syntax_spans.triples_for spans, 1, #text, source, lexer_for
    -- x (variable), then the part: SELECT_ (0..6 of 7 bytes), the hole, and " 1\n" after it
    assert.same 1, triples[1]
    assert.same 'variable', triples[2]
    assert.same 2, triples[3]
    assert.same 12, triples[4] -- the first stretch of the part
    assert.same 'table', type(triples[5])
    assert.same 'sql|embedded', triples[6]
    assert.same {1, 'keyword', 7, 8, 'whitespace', 8}, triples[5]
    assert.same 19, triples[7] -- the hole
    assert.same 'variable', triples[8]
    assert.same 23, triples[9]
    assert.same 23, triples[10] -- the second stretch of the part: " 1\n"
    assert.same 'sql|embedded', triples[12]
    assert.same {2, 'number', 3, 4, 'whitespace', 4}, triples[11]
    assert.same 26, triples[13] -- the constant after the part
    assert.same 'constant', triples[14]

  it 'gives the lexer the text of the part with each hole made x', ->
    spans = syntax_spans.parse_rows rows
    syntax_spans.triples_for spans, 1, #text, source, lexer_for
    assert.same {"SELECT xxxx 1\n"}, reading

  it 'cuts a chunk that starts or ends inside the part', ->
    spans = syntax_spans.parse_rows rows
    -- the chunk of bytes 14 to 21: "LECT {$"
    triples = syntax_spans.triples_for spans, 14, 8, source, lexer_for
    assert.same 1, triples[1]
    assert.same 'sql|embedded', triples[3]
    -- the lexer read the part from its start to the end of the chunk, so what comes before the chunk is known to it
    assert.same {'SELECT xxx'}, reading
    assert.same {1, 'keyword', 5, 6, 'whitespace', 6}, triples[2]

  it 'leaves the text embedded when the mode has no lexer', ->
    spans = syntax_spans.parse_rows rows
    triples = syntax_spans.triples_for spans, 1, #text, source, -> nil
    assert.same {12, 'embedded', 19}, {triples[4], triples[5], triples[6]}
    assert.same {19, 'variable', 23}, {triples[7], triples[8], triples[9]}
    assert.same {23, 'embedded', 26}, {triples[10], triples[11], triples[12]}

  it 'leaves the text embedded when there is no text to read', ->
    spans = syntax_spans.parse_rows rows
    triples = syntax_spans.triples_for spans, 12, 14, nil, lexer_for
    assert.same {1, 'embedded', 8}, {triples[1], triples[2], triples[3]}

  it 'moves the holes of a part with the text', ->
    spans = syntax_spans.parse_rows rows
    syntax_spans.edited spans, 13, 2, 0 -- two bytes typed in the first stretch of the part
    assert.equal 12, spans[2].start
    assert.equal 28, spans[2].stop
    assert.equal 21, spans[2].holes[1].start
    assert.equal 25, spans[2].holes[1].stop

  it 'drops a hole that is deleted', ->
    spans = syntax_spans.parse_rows rows
    syntax_spans.edited spans, 19, 0, 4 -- {$a} deleted
    assert.equal 0, #spans[2].holes
    assert.equal 22, spans[2].stop

  describe 'in a buffer', ->
    local buffer

    before_each ->
      howl.mode.register name: 'syntax_spans_test_sql', create: -> {comment_syntax: '--', lexer: -> {1, 'keyword', 7}}
      buffer = Buffer!
      buffer.text = text
      buffer.mode = {comment_syntax: '//', lexer: -> {}}

    after_each ->
      howl.mode.unregister 'syntax_spans_test_sql'

    it 'has the mode of the language inside the part, the mode of the file elsewhere', ->
      buffer.syntax_spans = syntax_spans.parse_rows "1\t2\tvariable\n12\t26\t@syntax_spans_test_sql\n19\t23\tvariable\n"
      buffer\restyle!
      buffer\lex!
      assert.equal '//', buffer\mode_at(1).comment_syntax
      assert.equal '//', buffer\mode_at(11).comment_syntax
      assert.equal '--', buffer\mode_at(12).comment_syntax
      assert.equal '--', buffer\mode_at(18).comment_syntax
      assert.equal '--', buffer\mode_at(19).comment_syntax -- at the end of a stretch (before the hole), as Howl has it
      assert.equal '//', buffer\mode_at(20).comment_syntax -- the hole is the file's own
      assert.equal '//', buffer\mode_at(22).comment_syntax
      assert.equal '--', buffer\mode_at(23).comment_syntax
      assert.equal '--', buffer\mode_at(25).comment_syntax
      assert.equal '--', buffer\mode_at(26).comment_syntax -- the end of the part, where the text of the part goes on
      assert.equal '//', buffer\mode_at(27).comment_syntax

    it 'colours the part with the lexer of its mode', ->
      buffer.syntax_spans = syntax_spans.parse_rows "12\t26\t@syntax_spans_test_sql\n"
      buffer\restyle!
      buffer\lex!
      assert.equal 'embedded:keyword', buffer._buffer.styling\at 12
      assert.equal 'embedded:keyword', buffer._buffer.styling\at 17
