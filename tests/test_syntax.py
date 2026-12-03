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
            "baredown": "# Title\n\n* item **bold** and *italic* `code`\n",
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

    def test_an_overlapping_span_is_left_out(self):
        found = [("keyword", 0, 5), ("string", 3, 8), ("number", 8, 9)]
        with mock.patch.object(syntax.highlight, "spans", return_value=found):
            spans = syntax.howl_spans("ecmascript", "x" * 9)
        self.assertEqual([(1, 6, "keyword"), (9, 10, "number")], spans)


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
