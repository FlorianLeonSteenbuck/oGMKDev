"""The syntax colours of the Howl editor from the Python tokenizers (ogmkdev.syntax): the mode of a file gives its tokenizer,
the spans are byte offsets of the UTF-8 text in the style names of Howl's theme, and the service computes them in a thread."""

import threading
import unittest
from unittest import mock

from ogmkdev import syntax
from ogmkdev.service import Cancelled


class LanguageForModeTests(unittest.TestCase):
    def test_the_modes_with_a_tokenizer_name_its_language(self):
        self.assertEqual("php", syntax.language_for("php", "index.php"))
        self.assertEqual("ecmascript", syntax.language_for("javascript", "app.js"))
        self.assertEqual("typescript", syntax.language_for("typescript", "app.ts"))
        self.assertEqual("python", syntax.language_for("python", "tool.py"))
        self.assertEqual("baredown", syntax.language_for("baredown", "notes.bd"))

    def test_jsx_and_tsx_files_have_their_own_tokenizers(self):
        self.assertEqual("jsx", syntax.language_for("javascript", "view.JSX"))
        self.assertEqual("tsx", syntax.language_for("typescript", "view.tsx"))

    def test_a_mode_without_a_tokenizer_keeps_its_own_lexer(self):
        self.assertIsNone(syntax.language_for("lua", "init.lua"))
        self.assertIsNone(syntax.language_for("", "notes"))


class HowlSpansTests(unittest.TestCase):
    def test_the_offsets_are_bytes_of_the_utf8_text(self):
        source = "// ä\nlet x;"  # the ä takes two bytes: the line comment is 5 bytes, the newline 1 byte
        spans = syntax.howl_spans("ecmascript", source)
        self.assertEqual([(1, 6, "comment"), (7, 10, "keyword"), (12, 13, "operator")], spans)
        encoded = source.encode("utf-8")
        self.assertEqual("// ä", encoded[spans[0][0] - 1:spans[0][1] - 1].decode("utf-8"))
        self.assertEqual("let", encoded[spans[1][0] - 1:spans[1][1] - 1].decode("utf-8"))

    def test_the_spans_are_in_order_and_do_not_overlap(self):
        samples = {
            "php": "<?php\nfunction f(?int $x): ?self { return $a ? 1 : 2; }\n$t = <<<SQL\nSELECT 1;\n    SQL;\n",
            "ecmascript": "const r = /ab+/g; let x = 'é' + 3; // hi\n",
            "typescript": "interface A<T> { x: number; y?: string }\n",
            "python": "def f(x: int) -> str:\n    '''doc'''\n    return f'{x}' # c\n",
            "baredown": "= Title\n\n- item **bold** and //italic// and |code|\n",
        }
        for language, source in samples.items():
            spans = syntax.howl_spans(language, source)
            self.assertTrue(spans, language)
            size = len(source.encode("utf-8"))
            last = 0
            for start, stop, style in spans:
                self.assertLess(last, start, language)
                self.assertLess(start, stop, language)
                self.assertLessEqual(stop, size + 1, language)
                self.assertTrue(style, language)
                last = stop - 1

    def test_the_styles_are_the_names_of_howl_s_theme(self):
        found = [("regexp", 0, 2), ("attribute", 3, 5), ("engine", 6, 9), ("keyword", 10, 12)]
        with mock.patch.object(syntax.highlight, "spans", return_value=found):
            spans = syntax.howl_spans("ecmascript", "x" * 12)
        self.assertEqual([(1, 3, "regex"), (4, 6, "member"), (7, 10, "type"), (11, 13, "keyword")], spans)

    def test_error_tokens_are_not_coloured(self):
        found = [("error", 0, 3), ("keyword", 4, 7)]
        with mock.patch.object(syntax.highlight, "spans", return_value=found):
            spans = syntax.howl_spans("ecmascript", "x" * 8)
        self.assertEqual([(5, 8, "keyword")], spans)

    def test_where_spans_overlap_the_later_one_is_shown(self):
        found = [("keyword", 0, 5), ("string", 3, 8), ("number", 8, 9)]
        with mock.patch.object(syntax.highlight, "spans", return_value=found):
            spans = syntax.howl_spans("ecmascript", "x" * 9)
        self.assertEqual([(1, 4, "keyword"), (4, 9, "string"), (9, 10, "number")], spans)


def coloured(language, source):
    """The (style, text) pairs of the coloured spans of source, as the editor shows them."""
    encoded = source.encode("utf-8")
    return [(style, encoded[start - 1:stop - 1].decode("utf-8"))
            for start, stop, style in syntax.howl_spans(language, source)]


class LanguageColourTests(unittest.TestCase):
    def test_php_colours_the_open_tag_and_the_operators_as_howl_does(self):
        pairs = coloured("php", "<?php\n$a = 1;\n")
        self.assertIn(("comment", "<?php"), pairs)
        self.assertIn(("variable", "$a"), pairs)
        self.assertIn(("operator", "="), pairs)
        self.assertIn(("operator", ";"), pairs)
        self.assertIn(("number", "1"), pairs)

    def test_a_baredown_heading_is_coloured_with_its_marker_on_top(self):
        self.assertEqual([("marker", "="), ("heading", " Title")], coloured("baredown", "= Title\n"))

    def test_baredown_inline_code_has_the_code_style(self):
        self.assertEqual([("code", "|x|")], coloured("baredown", "a |x| b\n"))

    def test_the_code_of_a_template_substitution_is_code(self):
        pairs = coloured("ecmascript", "const s = `a ${this} b`;\n")
        self.assertIn(("keyword", "this"), pairs)
        self.assertIn(("operator", "${"), pairs)
        self.assertIn(("operator", "}"), pairs)
        self.assertIn(("string", "`a "), pairs)
        self.assertIn(("string", " b`"), pairs)

    def test_the_name_after_type_interface_enum_or_class_is_a_type(self):
        pairs = coloured("typescript", "type Email = string;\nclass Box {}\n")
        self.assertIn(("type", "Email"), pairs)
        self.assertIn(("type", "Box"), pairs)


class SyntaxServiceTests(unittest.TestCase):
    def test_the_service_delivers_the_spans_of_the_request(self):
        delivered = []
        arrived = threading.Event()

        def deliver(result, error):
            delivered.append((result, error))
            arrived.set()

        service = syntax.SyntaxService(deliver)
        service.request("/work/index.php", "php", "php", "<?php $x;")
        self.assertTrue(arrived.wait(10))
        result, error = delivered[0]
        self.assertIsNone(error)
        self.assertEqual("/work/index.php", result["path"])
        self.assertEqual("php", result["mode"])
        self.assertIn((7, 9, "variable"), result["spans"])
        service.shutdown()

    def test_a_cancelled_job_computes_nothing(self):
        service = syntax.SyntaxService(lambda result, error: None)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(Cancelled):
            service.run(cancel, "a.php", "php", "php", "<?php $x;")


if __name__ == "__main__":
    unittest.main()
