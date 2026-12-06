"""The languages of the Preferences: a page for each language the program supports, and the files that the page speaks for.

A page is a place in the tree of the settings ("Languages / Python", "Languages / SQL / MySQL"). It speaks for the files whose
names its **section** matches, ``*.{py,pyw,pyi}`` for Python: what is set on the page is written to that section of the
EditorConfig file, which is how EditorConfig scopes anything to a kind of file. So the page of a language needs no format of its
own and no code that knows the language: the program reads the settings of a file as it always did.

Every page has the same settings, the ones that make sense for every language: how it is indented, the templates of its code, and
(where the language has versions) which version it is. The table below is data: a language that the program supports has a row
in it, and gets its page; the row names the language of :mod:`ogmkdev.languages` whose built-in templates the page lists.

The pages of the dialects of SQL stand below the SQL page, and speak for ``*.mysql.sql`` and the like (the files that
:func:`ogmkdev.languages.detect` takes for a dialect by their name).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .languages import LANGUAGES, SQL_DIALECT_SUFFIXES


@dataclass(frozen=True)
class Page:
    key: str                          # what the keys of its settings are made of: "python", "sql_mysql"
    name: str                         # its name in the tree
    extensions: Tuple[str, ...]       # the file extensions it speaks for ("mysql.sql" is one: the files of a SQL dialect)
    parent: str = ""                  # the key of the page it stands below
    language: str = ""                # the language of ogmkdev.languages whose built-in templates it lists ("": none)
    dialect: Optional[str] = None     # the dialect of that language (the built-in templates of the dialect replace the generic ones)
    layer: Optional[str] = None       # the template layer (mustache, twig) that its files are
    versions: Tuple[str, ...] = ()    # the versions of the language: the choices of its version setting
    default_version: str = ""
    version_label: str = ""
    older: Tuple[str, ...] = ()       # the sections an earlier version of the program wrote its version to: still read

    @property
    def glob(self) -> str:
        """The section it speaks for: ``*.py``, ``*.{py,pyw,pyi}``, or ``*.mustache.*`` for a template layer."""
        if self.layer:
            return f"*.{self.layer}.*"
        if len(self.extensions) == 1:
            return f"*.{self.extensions[0]}"
        return "*.{" + ",".join(self.extensions) + "}"

    @property
    def has_version(self) -> bool:
        return bool(self.versions)


def _registered(language: str, **more) -> Page:
    """The page of a language of :mod:`ogmkdev.languages`: its name and its extensions are the ones the program detects it by."""
    known = LANGUAGES[language]
    return Page(language, known.name, known.extensions, language=language, **more)


_SQL_NAMES = {"mysql": "MySQL", "mariadb": "MariaDB", "mssql": "MSSQL", "postgresql": "PostgreSQL", "oracle": "Oracle",
              "apache-hive": "Apache Hive"}


def _sql_dialect_pages() -> List[Page]:
    order = [name for name in _SQL_NAMES if name in SQL_DIALECT_SUFFIXES]
    return [Page(f"sql_{dialect.replace('-', '_')}", _SQL_NAMES[dialect], (f"{dialect}.sql",), parent="sql",
                 language="sql", dialect=dialect) for dialect in order]


PAGES: Tuple[Page, ...] = (
    _registered("php", versions=LANGUAGES["php"].dialects, default_version=LANGUAGES["php"].default_dialect or "",
                version_label="PHP version", older=("*.php",)),
    _registered("python", versions=LANGUAGES["python"].dialects, default_version=LANGUAGES["python"].default_dialect or "",
                version_label="Python version (2 or 3)"),
    _registered("ecmascript", versions=LANGUAGES["ecmascript"].dialects,
                default_version=LANGUAGES["ecmascript"].default_dialect or "", version_label="ECMAScript edition"),
    _registered("jsx"),
    _registered("typescript"),
    _registered("tsx"),
    _registered("sql", versions=LANGUAGES["sql"].dialects, default_version=LANGUAGES["sql"].default_dialect or "",
                version_label="SQL dialect of the files that do not name one (schema.mysql.sql does)"),
    *_sql_dialect_pages(),
    Page("go", "Go", ("go",)),
    Page("rust", "Rust", ("rs",)),
    Page("zig", "Zig", ("zig",)),
    Page("ruby", "Ruby", ("rb", "rake", "gemspec", "rbw")),
    Page("lua", "Lua", ("lua",)),
    Page("moonscript", "MoonScript", ("moon",)),
    Page("coffeescript", "CoffeeScript", ("coffee",)),
    Page("cython", "Cython", ("pyx", "pxd")),
    Page("dart", "Dart", ("dart",)),
    Page("nim", "Nim", ("nim", "nims", "nimble")),
    Page("pascal", "Pascal", ("pas", "pp", "dpk", "dpr", "lpr")),
    Page("lisp", "Lisp", ("lisp", "cl", "el", "hy", "sch", "scm", "sld", "sls", "ss", "fnl")),
    Page("terraform", "Terraform", ("tf", "tfvars")),
    Page("yaml", "YAML", ("yml", "yaml")),
    _registered("html"),
    Page("mustache", "Mustache", (), language="html", layer="mustache"),
    Page("twig", "Twig", (), language="html", layer="twig"),
    Page("jinja2", "Jinja2", ("j2", "jinja", "jinja2")),
    Page("erb", "ERB", ("erb", "rhtml")),
    Page("haml", "HAML", ("haml",)),
    Page("jade", "Jade", ("jade",)),
    _registered("vue"),
    _registered("svelte"),
    _registered("css"),
    _registered("scss"),
    _registered("sass"),
    _registered("less"),
    _registered("json"),
    _registered("xml"),
    _registered("xsd"),
    _registered("xslt"),
    _registered("svg"),
    _registered("markdown"),
    _registered("baredown"),
    Page("gherkin", "Gherkin", ("feature",)),
    Page("text", "Plain text", LANGUAGES["text"].extensions),
)
PAGES_BY_KEY: Dict[str, Page] = {page.key: page for page in PAGES}

# the part of the tree they all stand in
ROOT = "Languages"


def path_of(page: Page) -> Tuple[str, ...]:
    """The category of a page: ``("Languages", "SQL", "MySQL")``, the pages above it first."""
    names = [page.name]
    while page.parent:
        page = PAGES_BY_KEY[page.parent]
        names.insert(0, page.name)
    return (ROOT, *names)


def group_of(page: Page) -> str:
    """The category path of a page as the settings write it: "Languages / SQL / MySQL"."""
    return " / ".join(path_of(page))
