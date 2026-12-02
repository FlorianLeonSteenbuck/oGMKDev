-- The PHP lexer: heredoc and nowdoc markers (indented, with digits and underscores), the ? of nullable types, and the
-- closing tag of PHP code.
base = require 'moonscript.base'
lexers = (base.loadfile 'bundles/php/php_lexer.moon')!

-- the tokens of src as {style, text} pairs
tokens = (src, lexer = lexers.php) ->
  res = lexer src
  out = {}
  i = 1
  while i + 2 <= #res
    out[#out + 1] = {res[i + 1], src\sub(res[i], res[i + 2] - 1)}
    i += 3
  out

has_token = (toks, style, text) ->
  for t in *toks
    return true if t[1] == style and t[2] == text
  false

describe 'the PHP lexer', ->
  it 'ends a heredoc at a closing marker that is indented', ->
    toks = tokens "<?php\n$t = <<<SQL\nSELECT 1;\n    SQL;\n$x = 2;\n"
    assert.is_true has_token(toks, 'constant', 'SQL')
    assert.is_true has_token(toks, 'variable', '$x')

  it 'ends a nowdoc whose name has digits and underscores', ->
    toks = tokens "<?php\n$n = <<<'EOT_2'\nlit $n\nEOT_2;\n$y = 1;\n"
    assert.is_true has_token(toks, 'constant', 'EOT_2')
    assert.is_true has_token(toks, 'variable', '$y')

  it 'does not end a heredoc at a longer word that starts with the marker', ->
    toks = tokens "<?php\n$t = <<<SQL\nSQLX\nSQL;\n$y = 1;\n"
    assert.is_true has_token(toks, 'variable', '$y')

  it 'colours the ? of nullable types and of ternaries as operators', ->
    toks = tokens "<?php\nfunction f(?int $x): ?self { return $a ? 1 : 2; }\n"
    count = 0
    for t in *toks
      count += 1 if t[1] == 'operator' and t[2] == '?'
    assert.equal 3, count

  it 'does not colour the ? of a closing tag', ->
    toks = tokens "<?php\n$a = 1;\n?>\n"
    for t in *toks
      assert.not_equal '?', t[2]

describe 'the PHP lexer variables', ->
  it 'gives $name the variable style, also inside a string and a heredoc', ->
    toks = tokens "<?php\n$a = \"x $b\";\n$c = <<<EOT\n{$this->d}\nEOT;\n"
    assert.is_true has_token(toks, 'variable', '$a')
    assert.is_true has_token(toks, 'variable', '$b')
    assert.is_true has_token(toks, 'variable', '$this')
    assert.is_true has_token(toks, 'variable', '$c')
