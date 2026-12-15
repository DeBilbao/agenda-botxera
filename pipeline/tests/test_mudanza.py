"""Puente de mudanza a agendabotxera.eus (SPECS §12, 15-12-2026; se quita en junio de 2027).

Tests de texto sobre los ficheros de site/: el comportamiento se prueba en el navegador.
"""

import json
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
NEW_ORIGIN = "https://agendabotxera.eus"
GOATCOUNTER = "https://agendabotxera.goatcounter.com/count"  # recuento de visitas (test_estadisticas.py)
KEYS = ("mudanza.app", "mudanza.web", "mudanza.cerrar")


def read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def csp_directives() -> dict[str, list[str]]:
    match = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', read("index.html"))
    assert match, "no hay CSP en index.html"
    directives = {}
    for part in match.group(1).split(";"):
        tokens = part.split()
        if tokens:
            directives[tokens[0]] = tokens[1:]
    return directives


class MudanzaTest(unittest.TestCase):
    def test_new_origin_in_app(self) -> None:
        values = re.findall(r"const NEW_ORIGIN = '([^']*)';", read("js/app.js"))
        self.assertEqual(values, [NEW_ORIGIN])

    def test_csp_allows_only_the_new_origin_for_connect(self) -> None:
        directives = csp_directives()
        self.assertEqual(directives["connect-src"], ["'self'", NEW_ORIGIN, GOATCOUNTER])
        others = [name for name, values in directives.items() if name != "connect-src" and NEW_ORIGIN in values]
        self.assertEqual(others, [], "el dominio propio solo va en connect-src")

    def test_service_worker_lets_the_probe_through(self) -> None:
        text = read("sw.js")
        handler = text[text.index("addEventListener('fetch'"):]
        probe = handler.find("searchParams.has('mudanza')")
        self.assertNotEqual(probe, -1, "sw.js no deja pasar ?mudanza")
        self.assertLess(probe, handler.index("respondWith"), "?mudanza tiene que salir antes del primer respondWith")
        self.assertRegex(handler[probe:probe + 80], r"\)\)\s*return;")

    def test_texts(self) -> None:
        es = json.loads(read("i18n/es.json"))
        eu = json.loads(read("i18n/eu.json"))
        for key in KEYS:
            self.assertIsInstance(es.get(key), str, key)
            self.assertIn(key, eu)
            self.assertIs(eu[key].get("_revisar"), True, key)
            self.assertTrue(eu[key].get("texto"), key)
        for key in ("mudanza.app", "mudanza.web"):
            self.assertIn("agendabotxera.eus", es[key])
            self.assertIn("agendabotxera.eus", eu[key]["texto"])


if __name__ == "__main__":
    unittest.main()
