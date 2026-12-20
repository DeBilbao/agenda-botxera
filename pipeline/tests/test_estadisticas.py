"""Recuento de visitas con GoatCounter, sin su script (SPECS §12, 15-12-2026 y 20-12-2026).

Tests de texto sobre los ficheros de site/: el comportamiento se prueba en el navegador.
"""

import json
import re
import unittest
from pathlib import Path

from test_mudanza import csp_directives, read

SITE = Path(__file__).resolve().parents[2] / "site"
GOATCOUNTER = "https://zenbat.agendabotxera.eus/count"
TEXT_SUFFIXES = {".html", ".js", ".json", ".css", ".webmanifest", ".svg", ".txt", ".xml"}


def version() -> str:
    match = re.search(r"const VERSION = 'v(\d+)';", read("sw.js"))
    assert match, "no hay VERSION en sw.js"
    return match.group(1)


class CspTest(unittest.TestCase):
    def test_script_src_only_self(self) -> None:
        self.assertEqual(csp_directives()["script-src"], ["'self'"])

    def test_goatcounter_only_in_connect_and_img(self) -> None:
        directives = csp_directives()
        self.assertIn(GOATCOUNTER, directives["connect-src"])
        self.assertIn(GOATCOUNTER, directives["img-src"])
        others = [
            name for name, values in directives.items()
            if name not in ("connect-src", "img-src") and any("zenbat.agendabotxera.eus" in v for v in values)
        ]
        self.assertEqual(others, [])
        # Solo la ruta /count, no el origen entero.
        for name in ("connect-src", "img-src"):
            hosts = [v for v in directives[name] if "zenbat.agendabotxera.eus" in v]
            self.assertEqual(hosts, [GOATCOUNTER], name)
        # No queda el dominio viejo en ninguna directiva.
        for name, values in directives.items():
            self.assertFalse(any("goatcounter.com" in v for v in values), name)

    def test_no_goatcounter_script_anywhere(self) -> None:
        for path in SITE.rglob("*"):
            if path.is_file() and path.suffix in TEXT_SUFFIXES and "data" not in path.relative_to(SITE).parts[:1]:
                self.assertNotIn("gc.zgo.at", path.read_text(encoding="utf-8", errors="ignore"), str(path))


class StatsModuleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read("js/stats.js")

    def test_never_reads_the_query(self) -> None:
        self.assertNotIn("location.search", self.text)
        self.assertNotIn("URLSearchParams(location", self.text)
        self.assertNotIn("URLSearchParams(window.location", self.text)

    def test_guards(self) -> None:
        self.assertIn("const SITE_HOST = 'agendabotxera.eus';", self.text)
        for needle in ("navigator.webdriver", "state.ahora", "agenda-botxera:no-contar"):
            self.assertIn(needle, self.text, needle)
        # «No rastrear» y GPC no impiden contar (SPECS §12, 15-12-2026): que no vuelvan sin una decisión.
        for needle in ("doNotTrack", "globalPrivacyControl"):
            self.assertNotIn(needle, self.text, needle)
        self.assertNotIn("alert(", self.text)

    def test_external_referrer_only_origin(self) -> None:
        start = self.text.index("function externalReferrer()")
        end = self.text.index("\n}", start) + 2
        body = self.text[start:end]
        self.assertIn("new URL(ref)", body)
        self.assertIn("url.origin", body)
        self.assertIn("url.protocol !== 'http:'", body)
        self.assertIn("url.protocol !== 'https:'", body)
        self.assertRegex(body, r"return\s+url\.origin")
        self.assertNotIn("? ref :", body)

    def test_no_query_parameter_sent(self) -> None:
        # El parámetro q de GoatCounter (consulta) no se envía nunca.
        self.assertNotRegex(self.text, r"params\.set\('q'")
        self.assertNotRegex(self.text, r"\bq:")

    def test_new_endpoint_in_stats(self) -> None:
        self.assertIn(f"const ENDPOINT = '{GOATCOUNTER}';", self.text)
        self.assertNotIn("goatcounter.com", self.text)

    def test_domain_listed_in_index_comment(self) -> None:
        comment = re.search(r"<!-- URL pública:[^>]*-->", read("index.html"))
        self.assertIsNotNone(comment)
        self.assertIn("js/stats.js", comment.group(0))


class ServiceWorkerTest(unittest.TestCase):
    def test_other_origins_leave_before_respond_with(self) -> None:
        text = read("sw.js")
        handler = text[text.index("addEventListener('fetch'"):]
        leave = handler.find("if (url.origin !== self.location.origin) return;")
        self.assertNotEqual(leave, -1)
        self.assertLess(leave, handler.index("respondWith"))
        self.assertNotIn("goatcounter", text.lower())

    def test_shell_has_stats(self) -> None:
        self.assertIn(f"'js/stats.js?v={version()}'", read("sw.js"))


class AppTest(unittest.TestCase):
    def test_app_passes_state(self) -> None:
        text = read("js/app.js")
        self.assertIn(f"import {{ countView }} from './stats.js?v={version()}';", text)
        calls = re.findall(r"countView\(([^,)]+)", text)
        self.assertTrue(calls)
        self.assertEqual(set(calls), {"state"})


class TextsTest(unittest.TestCase):
    def test_footer_keys(self) -> None:
        es = json.loads(read("i18n/es.json"))
        eu = json.loads(read("i18n/eu.json"))
        for key in ("footer.stats", "footer.statsLink"):
            self.assertIsInstance(es.get(key), str, key)
            self.assertIs(eu[key].get("_revisar"), True, key)
            self.assertTrue(eu[key].get("texto"), key)
        self.assertNotIn("rastre", es["footer.stats"])
        self.assertIn('data-i18n="footer.stats"', read("index.html"))
        self.assertIn('href="https://www.goatcounter.com/help/gdpr" rel="noopener"', read("index.html"))


if __name__ == "__main__":
    unittest.main()
