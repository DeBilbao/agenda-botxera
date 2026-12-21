"""Categorías (SPECS §3.4): mapeo de KulturKlik y coherencia con el frontend."""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
from normalize import ALL_CATEGORIES, KK_TYPE_CATEGORY, category_slug, kk_category  # noqa: E402

SITE = Path(__file__).resolve().parents[2] / "site"


def _luminance(color: str) -> float:
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(color: str, base: str, amount: float) -> str:
    """Como color-mix(in srgb, color amount, base)."""
    return "#" + "".join(f"{round(amount * int(color[i:i + 2], 16) + (1 - amount) * int(base[i:i + 2], 16)):02x}"
                         for i in (1, 3, 5))


def css_block(css: str, selector: str) -> dict[str, str]:
    body = css[css.index(selector):]
    body = body[body.index("{") + 1:]
    depth, end = 1, 0
    for end, ch in enumerate(body):
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if depth == 0:
            break
    return dict(re.findall(r"(--[a-z0-9-]+):\s*(#[0-9a-f]{6})", body[:end]))


class KkCategoryTest(unittest.TestCase):
    def test_all_sixteen_types_are_mapped(self):
        self.assertEqual(sorted(KK_TYPE_CATEGORY), list(range(1, 17)))
        self.assertTrue(set(KK_TYPE_CATEGORY.values()) <= set(ALL_CATEGORIES))
        expected = {7: "bertsolarismo", 9: "cine", 13: "festival", 16: "fiestas", 1: "musica", 4: "teatro-danza",
                    5: "conferencias", 14: "infantiles", 8: "otros", 12: "otros", 15: "otros"}
        for code, category in expected.items():
            self.assertEqual(kk_category(code, "Algo", "Un sitio"), category, code)

    def test_unknown_or_missing_type(self):
        self.assertEqual(kk_category(99, "Algo", "Un sitio"), "otros")
        self.assertEqual(kk_category(None, "Algo", None), "otros")

    def test_umbrella_entries_are_festivals(self):
        self.assertEqual(kk_category(13, "Programa Gaztejazz Bilbon 2026", None), "festival")
        self.assertEqual(kk_category(4, "Programa Dantza Plazetan 2026", None), "festival")
        self.assertEqual(kk_category(15, "Programa Cabalgata Reyes Magos 2026-2027", None), "festival")
        # Con lugar no es un paraguas: manda el tipo
        self.assertEqual(kk_category(15, "Programa Zinetika Videodance Festival 2026 (Bilbao)", "Museo Guggenheim Bilbao"), "otros")
        # Las fiestas siguen siendo fiestas
        self.assertEqual(kk_category(16, "Programa Santo Tomás 2026 en Bilbao", None), "fiestas")
        self.assertEqual(kk_category(1, "Programación de jazz", None), "musica")  # «Programación» no es «Programa»

    def test_validation_rejects_unknown_category(self):
        agenda = {"version": build_data.SCHEMA_VERSION, "generado": "2026-12-10T12:00:00+01:00",
                  "fecha_feed": "2026-12-10", "fuente": {}, "eventos": [{
            "id": "1", "categoria": "inventada", "titulo": {"es": "a", "eu": "a"}, "enlaces": {"es": [], "eu": []},
            "inicio": "2026-12-10", "fin": "2026-12-10", "fuente": "kulturklik", "imagenes": []}]}
        self.assertTrue(any("categoría desconocida" in e for e in build_data.validate_agenda(agenda)))


class MunicipalCategoryTest(unittest.TestCase):
    def test_cine_from_the_municipal_feed(self):
        # El feed municipal trae «Cine» / «Zinema» desde el 13-12-2026
        self.assertEqual(category_slug("Cine"), "cine")
        self.assertEqual(category_slug("Zinema"), "cine")

    def test_categories_are_not_repeated(self):
        self.assertEqual(ALL_CATEGORIES.count("cine"), 1)
        self.assertEqual(len(ALL_CATEGORIES), len(set(ALL_CATEGORIES)))


class FrontendCoherenceTest(unittest.TestCase):
    """Cada categoría del pipeline tiene chip, color (claro y oscuro), icono y texto en es/eu."""

    def test_every_category_is_complete_in_the_site(self):
        filters = (SITE / "js" / "filters.js").read_text(encoding="utf-8")
        listed = re.findall(r"'([a-z-]+)'", re.search(r"CATEGORIES = \[(.*?)\]", filters, re.S).group(1))
        self.assertEqual(sorted(listed), sorted(ALL_CATEGORIES))

        css = (SITE / "css" / "main.css").read_text(encoding="utf-8")
        sprite = (SITE / "icons" / "sprite.svg").read_text(encoding="utf-8")
        i18n = {lang: json.loads((SITE / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("es", "eu")}
        for category in ALL_CATEGORIES:
            with self.subTest(category=category):
                # claro, oscuro automático y conmutador manual
                self.assertEqual(len(re.findall(rf"--cat-{category}:\s*#[0-9a-f]{{6}}", css)), 3)
                self.assertIn(f'[data-cat="{category}"] {{ --cat: var(--cat-{category}); }}', css)
                self.assertIn(f'<symbol id="cat-{category}"', sprite)
                for lang in i18n:
                    self.assertIn(f"cat.{category}", i18n[lang])

    def test_category_colors_pass_aa(self):
        # Texto de la categoría y número del marcador: 4,5:1 sobre la tarjeta.
        # Icono y ✓ del chip activo (fondo con un 14 % del color): 3:1, elemento gráfico.
        css = (SITE / "css" / "main.css").read_text(encoding="utf-8")
        for mode, selector in (("claro", ":root {"), ("oscuro", ':root[data-theme="dark"] {')):
            tokens = css_block(css, selector)
            surface = tokens["--surface"]
            for category in ALL_CATEGORIES:
                color = tokens[f"--cat-{category}"]
                with self.subTest(mode=mode, category=category, color=color):
                    self.assertGreaterEqual(contrast(color, surface), 4.5)
                    self.assertGreaterEqual(contrast(color, mix(color, surface, 0.14)), 3)

    def test_plan_colors_pass_aa(self):
        # «Planes» (fase 8): el color de paseo hace de color de categoría (texto, chip y marcador).
        # El segundo tono solo dibuja la otra etapa en el mapa: 3:1 como elemento gráfico.
        css = (SITE / "css" / "main.css").read_text(encoding="utf-8")
        self.assertIn('[data-cat="paseo"] { --cat: var(--cat-paseo); }', css)
        self.assertIn('[data-cat="imprescindible"] { --cat: var(--cat-imprescindible); }', css)
        for mode, selector in (("claro", ":root {"), ("oscuro", ':root[data-theme="dark"] {'), ("oscuro automático", ':root:not([data-theme="light"]) {')):
            tokens = css_block(css, selector)
            surface = tokens["--surface"]
            with self.subTest(mode=mode):
                self.assertGreaterEqual(contrast(tokens["--cat-paseo"], surface), 4.5)
                self.assertGreaterEqual(contrast(tokens["--cat-paseo"], mix(tokens["--cat-paseo"], surface, 0.14)), 3)
                self.assertGreaterEqual(contrast(tokens["--cat-paseo-2"], surface), 3)
                # Imprescindibles: texto de la categoría, chip y marcador, como el de paseo.
                self.assertGreaterEqual(contrast(tokens["--cat-imprescindible"], surface), 4.5)
                self.assertGreaterEqual(contrast(tokens["--cat-imprescindible"], mix(tokens["--cat-imprescindible"], surface, 0.14)), 3)
                # «Comer y beber» y «Destacados»: como el de paseo; Destacados usa el rojo de la marca.
                self.assertGreaterEqual(contrast(tokens["--cat-comer"], surface), 4.5)
                self.assertGreaterEqual(contrast(tokens["--cat-comer"], mix(tokens["--cat-comer"], surface, 0.14)), 3)
                destacado = tokens["--primary"]
                self.assertGreaterEqual(contrast(destacado, surface), 4.5)
                self.assertGreaterEqual(contrast(destacado, mix(destacado, surface, 0.14)), 3)
                # Chip marcado en el móvil: el texto es --primary-contrast sobre --cat.
                for color in (tokens["--cat-comer"], destacado):
                    self.assertGreaterEqual(contrast(tokens["--primary-contrast"], color), 4.5)

    def test_destacado_and_comer_colors(self):
        css = (SITE / "css" / "main.css").read_text(encoding="utf-8")
        self.assertIn("--cat-destacado: var(--primary); /* rojo de la marca: «Destacados» de «Planes» */", css)
        self.assertEqual(css.count("--cat-destacado: var(--primary);"), 3)
        self.assertIn("--cat-comer: #1b5e8c;     /* azul ría: «Comer y beber» de «Planes» */", css)
        self.assertEqual(css.count("--cat-comer: #8cc4ee;"), 2)

    def test_automatic_and_manual_dark_mode_match(self):
        css = (SITE / "css" / "main.css").read_text(encoding="utf-8")
        auto = css_block(css, ':root:not([data-theme="light"]) {')
        manual = css_block(css, ':root[data-theme="dark"] {')
        for category in ALL_CATEGORIES:
            self.assertEqual(auto[f"--cat-{category}"], manual[f"--cat-{category}"], category)


if __name__ == "__main__":
    unittest.main()
