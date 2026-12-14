"""Cada chip o casilla de filtro de la web tiene su clave en syncFilterControls().

syncFilterControls() (site/js/render.js) recorre todos los input[data-filter] del
documento. Un nombre de filtro sin clave en `selected` cortaba render() antes de
llegar al mapa (chips `pcat` de Planes, SPECS §12 «Volver de Planes»).
"""

import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"

# Formas en que el código crea un control con data-filter.
CREATE_PATTERNS = [
    re.compile(r"\bchip\(\s*'([\w-]+)'"),                 # chip('tipo', …) en planes.js
    re.compile(r"\bchip\(\s*\{\s*name:\s*'([\w-]+)'"),     # chip({ name: 'cat', … }) en render.js
    re.compile(r"\bcheckbox\(\s*'([\w-]+)'"),
    re.compile(r"'data-filter':\s*'([\w-]+)'"),
    re.compile(r'data-filter="([\w-]+)"'),
]


def created_filters() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    files = sorted(SITE.glob("js/*.js")) + [SITE / "index.html"]
    for path in files:
        text = path.read_text(encoding="utf-8")
        for pattern in CREATE_PATTERNS:
            for name in pattern.findall(text):
                found.setdefault(name, set()).add(path.name)
    return found


def selected_keys() -> set[str]:
    text = (SITE / "js" / "render.js").read_text(encoding="utf-8")
    body = re.search(r"export function syncFilterControls\(.*?\n\}", text, re.S)
    assert body, "no se encuentra syncFilterControls() en render.js"
    selected = re.search(r"const selected = \{(.*?)\};", body.group(0), re.S)
    assert selected, "no se encuentra `const selected = {…}` en syncFilterControls()"
    return set(re.findall(r"(?:^|,)\s*([A-Za-z_]\w*)\s*:", selected.group(1)))


class FilterControlsTest(unittest.TestCase):
    def test_extraction_finds_known_filters(self) -> None:
        # Si cambia la forma de crear chips, que el test lo note en vez de pasar vacío.
        found = created_filters()
        for name in ("cat", "gratis", "idioma", "distrito", "tipo", "pcat"):
            self.assertIn(name, found)

    def test_every_filter_has_a_selected_key(self) -> None:
        keys = selected_keys()
        missing = {name: sorted(files) for name, files in created_filters().items() if name not in keys}
        self.assertEqual(missing, {}, "filtros sin clave en `selected` de syncFilterControls()")


if __name__ == "__main__":
    unittest.main()
