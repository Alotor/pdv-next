"""pdv's Python scripts run on the oldest Python pdv supports, 3.11 (D19).

The container has a newer Python, so nothing there catches 3.12 syntax. The one such
syntax a script has used is a quote inside an f-string's braces that is the f-string's
own quote (PEP 701): 3.11 rejects it.
"""

import io
import sys
import tokenize
import unittest

from pdv import recipes


def quote_of(token: str) -> str:
    body = token.lstrip("rRbBuUfF")
    return body[:3] if body[:3] in ('"""', "'''") else body[:1]


def reused_quotes(source: str) -> list[int]:
    """Lines where a string inside an f-string uses the f-string's own quote."""
    found, open_quotes = [], []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.FSTRING_START:
            if quote_of(tok.string) in open_quotes:
                found.append(tok.start[0])
            open_quotes.append(quote_of(tok.string))
        elif tok.type == tokenize.FSTRING_END:
            open_quotes.pop()
        elif tok.type == tokenize.STRING and open_quotes and quote_of(tok.string) in open_quotes:
            found.append(tok.start[0])
    return found


def python_scripts():
    return [p for p in sorted(recipes.SCRIPTS.iterdir())
            if p.is_file() and p.read_text().startswith("#!/usr/bin/env python3")]


@unittest.skipIf(sys.version_info < (3, 12), "3.11 compiles the scripts itself")
class ScriptsRunOn311Test(unittest.TestCase):
    def test_no_f_string_reuses_its_quote(self):
        self.assertTrue(python_scripts())
        for path in python_scripts():
            with self.subTest(script=path.name):
                self.assertEqual(reused_quotes(path.read_text()), [])

    def test_the_check_finds_a_reused_quote(self):
        self.assertEqual(reused_quotes("x = f'{a} {d['k']}'\n"), [1])
        self.assertEqual(reused_quotes("x = f'{a} {d[\"k\"]}'\n"), [])


class ScriptsCompileTest(unittest.TestCase):
    def test_each_python_script_compiles(self):
        for path in python_scripts():
            with self.subTest(script=path.name):
                compile(path.read_text(), str(path), "exec")


if __name__ == "__main__":
    unittest.main()
