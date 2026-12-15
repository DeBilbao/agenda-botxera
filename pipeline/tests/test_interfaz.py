"""Logo a la portada, botones con texto y orden de «Planes» (SPECS §5.2, §5.3 y §12, 15-12-2026).

Tests de texto sobre site/: el comportamiento se prueba en el navegador.
"""

import json
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
NEW_KEYS = ("brand.home", "view.toMap", "view.toList")


def read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def strings(lang: str) -> dict:
    return json.loads(read(f"i18n/{lang}.json"))


def tag(html: str, pattern: str) -> str:
    match = re.search(pattern, html, re.S)
    assert match, pattern
    return match.group(0)


class InterfazTest(unittest.TestCase):
    def test_brand_goes_home(self) -> None:
        brand = tag(read("index.html"), r'<a class="brand"[^>]*>')
        self.assertIn('data-action="home"', brand)
        self.assertNotIn("data-view", brand)
        self.assertIn('href="./"', brand)
        self.assertIn('data-i18n-aria="brand.home"', brand)

    def test_app_handles_home(self) -> None:
        app = read("js/app.js")
        self.assertIn("target.dataset.action === 'home'", app)
        body = app[app.index("function goHome()"):]
        body = body[: body.index("\n}\n")]
        self.assertIn("clearFilters(state)", body)
        self.assertIn("vista: 'hoy'", body)
        self.assertIn("modo: 'lista'", body)
        self.assertIn("nearRadius = 0", body)
        self.assertIn("push: true", body)
        self.assertNotIn("tipos", body, "el logo no toca los chips de Planes")

    def test_buttons_have_text(self) -> None:
        html = read("index.html")
        filters = tag(html, r'<button class="filters-button".*?</button>')
        mode = tag(html, r'<button class="view-toggle".*?</button>')
        self.assertRegex(filters, r'<span data-i18n="filters\.open"></span>')
        self.assertRegex(mode, r'<span data-i18n="view\.map"></span>')
        self.assertNotIn("aria-pressed", mode, "no es un interruptor: nombra la otra vista")
        self.assertNotIn('role="group"', mode)

    def test_used_keys_exist(self) -> None:
        sources = [read("index.html")] + [p.read_text(encoding="utf-8") for p in sorted((SITE / "js").glob("*.js"))]
        used = set()
        for text in sources:
            used.update(re.findall(r'data-i18n(?:-aria|-placeholder)?="([^"]+)"', text))
            used.update(re.findall(r"""\bt\(\s*'([\w.]+)'""", text))
        # Claves que syncModeButton() compone en app.js.
        used.update(f"view.{d}{p}" for d in ("toMap", "toList") for p in ("", "Plans"))
        used.update(("view.list", "view.map"))
        for lang in ("es", "eu"):
            missing = sorted(key for key in used if key not in strings(lang))
            self.assertEqual(missing, [], lang)
        self.assertNotIn("view.label", strings("es"))
        self.assertNotIn("view.label", strings("eu"))

    def test_new_basque_texts_to_review(self) -> None:
        eu = strings("eu")
        for key in (*NEW_KEYS, "view.toMapPlans", "view.toListPlans"):
            self.assertIs(eu[key].get("_revisar"), True, key)
        self.assertTrue(strings("es")["view.toMap"].startswith(strings("es")["view.map"]))
        self.assertTrue(strings("es")["view.toList"].startswith(strings("es")["view.list"]))
        self.assertTrue(strings("es")["brand.home"].startswith(strings("es")["app.name"]))

    def test_imprescindibles_first(self) -> None:
        planes = read("js/planes.js")
        types = re.search(r"export const PLAN_TYPES = \[([^\]]*)\]", planes).group(1)
        self.assertEqual(re.findall(r"'(\w+)'", types)[0], "imprescindible")
        files = re.search(r"const FILES = \[([^\]]*)\]", planes).group(1)
        self.assertLess(files.index("imprescindibles.json"), files.index("planes.json"))


if __name__ == "__main__":
    unittest.main()
