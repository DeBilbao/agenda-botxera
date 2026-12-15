"""Las URL de JS, CSS y JSON de la app llevan ?v=<VERSION> de site/sw.js (SPECS §12, 13-12-2026).

Con módulos ES, una copia vieja de un solo fichero (caché HTTP o CDN) rompe todo el arranque.
Versionar las URL obliga al navegador a pedir el conjunto nuevo entero; este test evita olvidar
alguna al subir la versión.
"""

import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
# Sin ?v=: crece con la cola de lugares y el service worker lo pide a la red primero (SPECS §12, 15-12-2026).
UNVERSIONED = {"planes/imprescindibles.json"}
LOCAL_ASSET = re.compile(r"""(['"`])((?:\./|js/|css/|i18n/|planes/|vendor/)[^'"`?\s]*\.(?:js|css|json))(\?[^'"`\s]*)?\1""")


def version() -> str:
    match = re.search(r"const VERSION = 'v(\d+)'", (SITE / "sw.js").read_text(encoding="utf-8"))
    assert match, "No se encuentra VERSION en sw.js"
    return match.group(1)


def assets(text: str) -> list[tuple[str, str]]:
    return [(m.group(2), m.group(3) or "") for m in LOCAL_ASSET.finditer(text)]


class VersionedUrlsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.query = f"?v={version()}"

    def check(self, where: str, found: list[tuple[str, str]]) -> None:
        self.assertTrue(found, f"{where}: no se ha encontrado ninguna URL")
        for path, query in found:
            with self.subTest(where=where, path=path):
                if path in UNVERSIONED:
                    self.assertEqual(query, "", f"{where}: {path} no lleva ?v= (va network-first)")
                else:
                    self.assertEqual(query, self.query, f"{where}: {path} debe llevar {self.query}")

    def test_js_imports_fetches_and_leaflet(self) -> None:
        for path in sorted((SITE / "js").glob("*.js")):
            text = path.read_text(encoding="utf-8")
            found = assets(text)
            # Todo import relativo cuenta, estático o dinámico.
            imports = re.findall(r"""(?:from\s+|import\s*\(\s*|import\s+)'(\.[^']*)'""", text)
            self.assertEqual(len(imports), sum(1 for p, _ in found if p.startswith("./")), path.name)
            if found:
                self.check(f"js/{path.name}", found)

    def test_index_html(self) -> None:
        html = (SITE / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r"""(?:src|href)="((?!https?:|//)[^"]+\.(?:js|css)(?:\?[^"]*)?)\"""", html)
        self.assertTrue(refs)
        for ref in refs:
            with self.subTest(ref=ref):
                self.assertTrue(ref.endswith(self.query), f"index.html: {ref} debe llevar {self.query}")

    def test_sw_shell(self) -> None:
        sw = (SITE / "sw.js").read_text(encoding="utf-8")
        shell = re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)
        found = assets(shell)
        self.check("sw.js SHELL", found)
        # Todos los JS de la app están en la caché (Leaflet no: se carga solo con el mapa).
        listed = {p for p, _ in found}
        for path in (SITE / "js").glob("*.js"):
            with self.subTest(js=path.name):
                self.assertIn(f"js/{path.name}", listed)
        self.assertFalse(listed & UNVERSIONED, "imprescindibles.json no va en SHELL")

    def test_places_index_is_network_first(self):
        sw = (SITE / "sw.js").read_text(encoding="utf-8")
        self.assertIn("const PLACES_PATH = 'planes/imprescindibles.json';", sw)
        handler = sw[sw.index("addEventListener('fetch'"):]
        branch = handler.index("endsWith(`/${PLACES_PATH}`)")
        self.assertLess(branch, handler.index("request.mode === 'navigate'"))
        self.assertIn("networkFirstData(event, request, PLACES_PATH)", handler[branch:branch + 160])
        planes = (SITE / "js" / "planes.js").read_text(encoding="utf-8")
        self.assertIn("'planes/imprescindibles.json'", planes)


if __name__ == "__main__":
    unittest.main()
