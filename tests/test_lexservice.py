"""The tokenizer registry and the token service: every language has one tokenizer, the highlighting uses it, and the
service runs a tokenization in its own thread and delivers the spans."""

import threading
import unittest

from ogmkdev import highlight, lexservice
from ogmkdev.lexers import ecmascript_lexer


class RegistryTests(unittest.TestCase):
    def test_the_registered_languages_include_the_python_lexers(self):
        for language in ("ecmascript", "typescript", "tsx", "jsx", "php", "sql", "python", "pypy", "baredown"):
            self.assertIn(language, lexservice.languages())

    def test_an_unknown_language_has_no_tokens(self):
        self.assertIsNone(lexservice.tokens("cobol", "x"))

    def test_the_tokens_are_those_of_the_lexer(self):
        source = "const a = 1;"
        self.assertEqual([(t.kind, t.start, t.end) for t in ecmascript_lexer.tokenize(source)],
                         [(t.kind, t.start, t.end) for t in lexservice.tokens("ecmascript", source)])

    def test_highlight_spans_come_from_the_registry(self):
        spans = highlight.spans("ecmascript", "const a = 1;")
        self.assertIn(("keyword", 0, 5), spans)


class TokenServiceTests(unittest.TestCase):
    def _run(self, service, *args):
        done = threading.Event()
        results = []
        service._deliver = lambda result, error: (results.append((result, error)), done.set())
        service.request(*args)
        self.assertTrue(done.wait(10))
        return results

    def test_the_service_delivers_the_spans_of_the_job(self):
        service = lexservice.TokenService(lambda result, error: None)
        results = self._run(service, "ecmascript", "let x;")
        spans, error = results[0]
        self.assertIsNone(error)
        self.assertIn(("keyword", 0, 3), [(t[0], t[1], t[2]) for t in spans])
        service.shutdown()

    def test_an_unknown_language_delivers_none(self):
        service = lexservice.TokenService(lambda result, error: None)
        self.assertEqual([(None, None)], self._run(service, "cobol", "x"))
        service.shutdown()


if __name__ == "__main__":
    unittest.main()
