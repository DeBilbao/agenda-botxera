"""«Exposición permanente» en la ficha de los eventos de más de un año (SPECS §12, 16-12-2026).

Comprobaciones estáticas de los ficheros de site/: el comportamiento se prueba en el navegador.
"""

import json
import re
import unittest
from pathlib import Path

from test_mudanza import read

SITE = Path(__file__).resolve().parents[2] / "site"


def block(text: str, header: str) -> str:
    start = text.index(header)
    end = text.index("\n}", start) + 2
    return text[start:end]


class DatesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read("js/dates.js")

    def test_is_long_running(self) -> None:
        self.assertIn("export function isLongRunning(event)", self.text)
        body = block(self.text, "function isLongRunning(event)")
        self.assertRegex(body, r"daysBetween\(event\.inicio,\s*event\.fin\)\s*>\s*366")

    def test_format_short_year(self) -> None:
        self.assertIn("export function formatShortYear(iso)", self.text)
        body = block(self.text, "function formatShortYear(iso)")
        self.assertIn("t('date.shortYear', fields(iso))", body)

    def test_fields_returns_year(self) -> None:
        body = block(self.text, "function fields(iso)")
        self.assertRegex(body, r"anio:\s*date\.getUTCFullYear\(\)")


class DetailTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read("js/detail.js")

    def test_imports_new_helpers(self) -> None:
        self.assertRegex(
            self.text,
            r"import \{[^}]*formatShortYear[^}]*isLongRunning[^}]*\} from './dates\.js\?v=\d+';",
        )

    def test_dates_uses_long_running_and_year(self) -> None:
        body = block(self.text, "function dates(event)")
        self.assertIn("isLongRunning(event)", body)
        self.assertIn("'detail.permanentExhibition'", body)
        self.assertIn("'detail.permanent'", body)
        self.assertIn("formatShortYear(event.inicio)", body)
        self.assertIn("formatShortYear(event.fin)", body)

    def test_actions_hides_calendar(self) -> None:
        body = block(self.text, "function actions(event)")
        self.assertRegex(body, r"isLongRunning\(event\)\s*\?\s*null\s*:\s*h\('button'")


class TextsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.es = json.loads(read("i18n/es.json"))
        self.eu = json.loads(read("i18n/eu.json"))

    def test_keys_in_both_languages(self) -> None:
        for key in ("detail.permanentExhibition", "detail.permanent", "date.shortYear"):
            with self.subTest(key=key):
                self.assertIsInstance(self.es.get(key), str, key)
                self.assertTrue(self.es[key])
                self.assertIsInstance(self.eu.get(key), dict, key)
                self.assertIs(self.eu[key].get("_revisar"), True, key)
                self.assertTrue(self.eu[key].get("texto"), key)


if __name__ == "__main__":
    unittest.main()
