"""Interfaz en cuatro idiomas: diccionarios, selector, hreflang y service worker (SPECS §5.6, §12).

Tests de texto sobre site/: el comportamiento se prueba en el navegador.
"""

import json
import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
VAR = re.compile(r"\{(\w+)\}")


def read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def langs() -> list[str]:
    match = re.search(r"export const LANGS = \[([^\]]*)\]", read("js/i18n.js"))
    assert match, "No se encuentra export const LANGS en js/i18n.js"
    return re.findall(r"'([a-z]+)'", match.group(1))


def strings(lang: str) -> dict:
    return json.loads(read(f"i18n/{lang}.json"))


def texto(value) -> str:
    return value["texto"] if isinstance(value, dict) else value


class DiccionariosTest(unittest.TestCase):
    def test_todos_los_idiomas_tienen_las_mismas_claves_y_forma(self) -> None:
        es = strings("es")
        for lang in langs():
            if lang == "es":
                continue
            other = strings(lang)
            self.assertEqual(set(other), set(es), lang)
            for key, base in es.items():
                with self.subTest(lang=lang, key=key):
                    value = other[key]
                    if isinstance(base, list):
                        self.assertIsInstance(value, list)
                        self.assertEqual(len(value), len(base))
                        self.assertTrue(all(isinstance(x, str) and x for x in value))
                    else:
                        self.assertIsInstance(value, (str, dict))
                        text = texto(value)
                        self.assertIsInstance(text, str)
                        self.assertTrue(text)
                        if isinstance(value, dict):
                            self.assertIsInstance(value.get("texto"), str)
                            if "_revisar" in value:
                                self.assertIs(value["_revisar"], True)
                        self.assertEqual(set(VAR.findall(text)), set(VAR.findall(texto(base))), key)

    def test_clave_de_aviso_en_todos_los_idiomas(self) -> None:
        for lang in langs():
            self.assertIn("content.translateHint", strings(lang), lang)
        self.assertEqual(texto(strings("es")["content.translateHint"]),
                         "En castellano, tal como lo publica la fuente. Tu navegador puede traducirlo.")
        self.assertEqual(texto(strings("en")["content.translateHint"]),
                         "In Spanish, as published by the source. Your browser can translate it.")
        self.assertEqual(texto(strings("fr")["content.translateHint"]),
                         "En espagnol, tel que publié par la source. Votre navigateur peut le traduire.")

    def test_fechas_en_y_fr(self) -> None:
        en, fr = strings("en"), strings("fr")
        self.assertEqual(texto(en["date.long"]), "{diaSemana}, {diaLong} {mesGen}")
        self.assertEqual(texto(en["date.short"]), "{dia} {mesCorto}")
        self.assertEqual(texto(fr["date.long"]), "{diaSemana} {diaLong} {mesGen}")
        self.assertEqual(texto(fr["date.short"]), "{dia} {mesCorto}")


class AvisoTraducirTest(unittest.TestCase):
    def test_evento_debajo_del_titulo_y_no_en_fill_detail(self) -> None:
        detail = read("js/detail.js")
        render = detail[detail.index("export function renderDetail("):]
        self.assertRegex(render, r"titleBlock\(title,\s*translateHint\(event\.titulo\)\)")
        self.assertLess(render.index("titleBlock("), render.index("statusNotice(event)"))
        self.assertLess(render.index("statusNotice(event)"), render.index("badges(event"))
        fill = detail[detail.index("export function fillDetail("):]
        fill = fill[: fill.index("\n}\n")]
        self.assertNotIn("translateHint", fill)

    def test_plan_debajo_del_titulo_y_fuera_de_fuentes(self) -> None:
        planes = read("js/planes.js")
        attr = planes[planes.index("function attribution("):]
        attr = attr[: attr.index("\n}\n")]
        self.assertNotIn("translateHint", attr)
        self.assertNotIn("detail__translate-hint", attr)
        render = planes[planes.index("export function renderPlanDetail("):]
        self.assertRegex(render, r"titleBlock\(title,\s*hint \? hintElement\(hint\) : null\)")
        hint_fn = planes[planes.index("function planHintText("):]
        hint_fn = hint_fn[: hint_fn.index("\n}\n")]
        self.assertIn("ficha?.texto", hint_fn)
        self.assertIn("plan.nota", hint_fn)
        self.assertIn("plan.descripcion", hint_fn)
        self.assertNotIn("plan.titulo", hint_fn)

    def test_estilo_discreto(self) -> None:
        css = read("css/main.css")
        self.assertIn(".detail__title-block { display: grid; gap: 0.25rem; }", css)
        match = re.search(r"\.detail__translate-hint\s*\{([^}]*)\}", css)
        self.assertIsNotNone(match)
        rule = match.group(1)
        self.assertIn("color: var(--muted)", rule)
        self.assertIn("font-size: 0.8125rem", rule)
        self.assertIn("margin: 0", rule)
        self.assertNotRegex(rule, r"background|border|animation")


class ListaDeIdiomasTest(unittest.TestCase):
    def test_un_solo_sitio_para_la_lista(self) -> None:
        expected = ["es", "eu", "en", "fr"]
        listed = langs()
        self.assertEqual(listed, expected)
        files = sorted(path.stem for path in (SITE / "i18n").glob("*.json"))
        self.assertEqual(files, sorted(listed))

        html = read("index.html")
        options = re.findall(r'data-lang="([^"]+)" data-code="([^"]+)" lang="([^"]+)"', html)
        self.assertEqual([option[0] for option in options], listed)
        for lang, code, attr_lang in options:
            self.assertEqual(attr_lang, lang)
        self.assertEqual([option[1] for option in options], ["ES", "EUS", "EN", "FR"])

        links = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', html))
        self.assertEqual(set(links), set(listed) | {"x-default"})
        for lang in listed:
            self.assertEqual(links[lang], f"https://agendabotxera.eus/?lang={lang}")

        boot = read("js/boot.js")
        match = re.search(r"\[\?&\]lang=\(([^)]+)\)", boot)
        self.assertIsNotNone(match, "No se encuentra la expresión [?&]lang= de boot.js")
        self.assertEqual(match.group(1).split("|"), listed)

        sw = read("sw.js")
        shell = re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)
        shell_dicts = sorted(set(re.findall(r"'i18n/([a-z]+)\.json\?v=\d+'", shell)))
        self.assertEqual(shell_dicts, sorted(listed))


if __name__ == "__main__":
    unittest.main()
