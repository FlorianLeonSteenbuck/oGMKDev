# Third-party notices

## KDevelop (GPL-2.0-or-later)
`kdevelop/` is a copy of https://github.com/KDE/kdevelop at commit e09ea0cf98b31e504d6e941373bef8550a5fd6f6.
Its license terms apply to those files (see `kdevelop/LICENSES/`). Rewritten parts are derivative
works and are distributed under GPL-2.0-or-later (`LICENSE`).

## Howl (MIT)
`ogmkdev/lexers/sql_keywords.py` and `ogmkdev/lexers/sql_lexer.py` port the keyword list and rule
order of `bundles/basic_modes/lexers/sql.lua` from https://github.com/howl-editor/howl.

The lexer modules of `ogmkdev/lexers/` whose docstring names a Howl lexer (`howl/bundles/*/*_lexer.moon`) port that
lexer, with `dsl.py` and `peg.py` as the helpers of `howl/lib/howl/util/lpeg_lexer.moon`. `baredown_lexer.py` ports this
project's own bundle, `howl/bundles/baredown`, and is not part of that list.

MIT License (Howl)
Copyright 2006-2012 Mitchell; Copyright 2012-2023 Nils Nordman and the Howl developers.
Permission is granted, free of charge, to use, copy, modify, merge, publish, distribute, sublicense
and/or sell copies of the software, provided that the above copyright notice and this permission
notice appear in all copies. The software is provided "as is", without warranty of any kind.
