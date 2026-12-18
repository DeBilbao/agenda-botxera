"""El service worker solo guarda HTML como portada (SPECS §12, 18-12-2026).

Tests de texto sobre site/sw.js: el comportamiento se prueba en el navegador.
"""

import re
import unittest
from pathlib import Path

SW = Path(__file__).resolve().parents[2] / "site" / "sw.js"


def function_body(text: str, name: str) -> str:
    """Cuerpo de una función de nivel superior: hasta la siguiente línea que empieza por «}»."""
    start = re.search(rf"^(async )?function {name}\(", text, re.M)
    assert start, f"no hay function {name} en sw.js"
    end = text.index("\n}", start.end())
    return text[start.start():end + 2]


class NavegacionesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sw = SW.read_text(encoding="utf-8")
        self.handler = self.sw[self.sw.index("addEventListener('fetch'"):]

    def test_only_the_app_page_is_answered(self) -> None:
        branch = self.handler[self.handler.index("request.mode === 'navigate'"):]
        branch = branch[:branch.index("} else {")]
        self.assertRegex(branch, r"if \(isAppPage\(url\)\) event\.respondWith\(navigate\(event, request\)\);")
        page = function_body(self.sw, "isAppPage")
        self.assertIn("self.registration.scope", page)
        self.assertIn("index.html", page)
        self.assertNotIn("search", page, "la portada se reconoce con cualquier ?query")

    def test_navigation_stores_only_html(self) -> None:
        nav = function_body(self.sw, "navigate")
        self.assertIn("isAppHtml", nav)
        self.assertIn("new URL('index.html', self.registration.scope)", nav)
        html = function_body(self.sw, "isAppHtml")
        self.assertIn("headers.get('Content-Type')", html)
        self.assertIn("startsWith('text/html')", html)
        self.assertIn("response.ok", html)
        self.assertIn("response.type === 'basic'", html)

    def test_cache_put_is_awaited(self) -> None:
        body = function_body(self.sw, "cacheFirst")
        self.assertRegex(body, r"await cache\.put\(cacheKey, response\.clone\(\)\)")
        self.assertNotRegex(body, r"(?<!await )cache\.put\(")
        self.assertIn("event.waitUntil(refresh", body)
        self.assertIn("canStore(response)", body)

    def test_data_branches_go_first(self) -> None:
        navigate = self.handler.index("request.mode === 'navigate'")
        for needle in ("searchParams.has('mudanza')", "DATA_PATH", "WEATHER_PATH", "PLACES_PATH", "DETAILS_DIR"):
            with self.subTest(needle=needle):
                self.assertLess(self.handler.index(needle), navigate)


if __name__ == "__main__":
    unittest.main()
