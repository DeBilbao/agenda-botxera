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
        i18n_js = read("js/i18n.js")
        match = re.search(r"export const LANGS = \[([^\]]*)\]", i18n_js)
        self.assertIsNotNone(match, "No se encuentra export const LANGS en js/i18n.js")
        for lang in re.findall(r"'([a-z]+)'", match.group(1)):
            missing = sorted(key for key in used if key not in strings(lang))
            self.assertEqual(missing, [], lang)
            self.assertNotIn("view.label", strings(lang))

    def test_new_basque_texts_to_review(self) -> None:
        eu = strings("eu")
        for key in (*NEW_KEYS, "view.toMapPlans", "view.toListPlans"):
            self.assertIs(eu[key].get("_revisar"), True, key)
        self.assertTrue(strings("es")["view.toMap"].startswith(strings("es")["view.map"]))
        self.assertTrue(strings("es")["view.toList"].startswith(strings("es")["view.list"]))
        self.assertTrue(strings("es")["brand.home"].startswith(strings("es")["app.name"]))

    def test_destacados_then_imprescindibles_first(self) -> None:
        # Destacados primero (SPECS §12, 21-12-2026); después, como antes, Imprescindibles.
        planes = read("js/planes.js")
        types = re.search(r"export const PLAN_TYPES = \[([^\]]*)\]", planes).group(1)
        self.assertEqual(re.findall(r"'(\w+)'", types), ["destacado", "imprescindible", "comer", "paseo"])
        files = re.search(r"const FILES = \[([^\]]*)\]", planes).group(1)
        self.assertLess(files.index("imprescindibles.json"), files.index("planes.json"))

    def test_manifest_icon_name(self) -> None:
        manifest = json.loads(read("manifest.webmanifest"))
        self.assertEqual(manifest["name"], "Agenda Botxera")
        self.assertEqual(manifest["short_name"], "Agenda Botxera")


class AvisoDatosViejosTest(unittest.TestCase):
    """Solo se promete la publicación fiable de las 7:45; el cron horario no da otra hora (SPECS §5.7)."""

    def test_horas_en_una_constante(self) -> None:
        app = read("js/app.js")
        self.assertNotIn("UPDATE_TIMES", app)
        self.assertNotIn("UPDATE_MINUTE", app)
        self.assertNotIn("PUBLISH_MARGIN_MIN", app)
        self.assertIn("const FIRST_RELIABLE_UPDATE = '7:45';", app)
        self.assertIn("const STALE_EARLY_END_MIN = 8 * 60;", app)
        self.assertIn("renderStatus(now.date, now.time);", app)
        self.assertIn("staleStatus(data.fecha_feed, today, time)", app)
        body = app[app.index("function staleStatus("):]
        body = body[: body.index("\n}\n")]
        self.assertIn("feedDay < addDays(today, -1) || toMinutes(time) >= STALE_EARLY_END_MIN", body)
        self.assertIn("return { key: 'status.staleEarly', hora: FIRST_RELIABLE_UPDATE };", body)
        self.assertIn("status.stale", body)
        self.assertNotIn("status.staleNext", body)
        self.assertNotIn("new Date", body)

    def test_textos(self) -> None:
        es = strings("es")
        self.assertEqual(es["status.staleEarly"],
                         "Datos del {fecha}. Los de hoy se publican hacia las {hora}.")
        for lang in ("es", "eu", "en", "fr"):
            self.assertNotIn("status.staleNext", strings(lang), lang)
        for lang in ("eu", "en", "fr"):
            self.assertIs(strings(lang)["status.staleEarly"].get("_revisar"), True, f"{lang}:status.staleEarly")


if __name__ == "__main__":
    unittest.main()


class FocoTiempoTest(unittest.TestCase):
    """El titular del tiempo recibe el foco; sin recuadro con puntero, con él con teclado (SPECS §12, 16-12-2026)."""

    def test_title_gets_focus_marked_by_input(self) -> None:
        app = read("js/app.js")
        go = app[app.index("function goToView("):]
        self.assertIn("if (vista === 'tiempo') focusWeatherTitle();", go[: go.index("\n}\n")])
        body = app[app.index("function focusWeatherTitle()"):]
        body = body[: body.index("\n}\n")]
        self.assertIn("lastInput === 'pointer'", body)
        self.assertIn("title.dataset.pointerFocus = ''", body)
        self.assertIn("title.focus({ preventScroll: true })", body)
        # La marca se quita al perder el foco y al pulsar una tecla.
        self.assertIn("delete title.dataset.pointerFocus", body)
        self.assertIn("addEventListener('blur', unmark)", body)
        self.assertIn("addEventListener('keydown', unmark, true)", body)
        # El foco se da siempre, también con puntero (no solo con teclado).
        self.assertGreater(body.index("title.focus("), body.index("lastInput === 'pointer'"))
        self.assertNotIn("return;\n  }\n  title.focus", body)

    def test_ring_only_without_pointer_mark(self) -> None:
        css = read("css/main.css")
        self.assertRegex(css, r"\.weather__title:focus \{ outline: none; \}")
        rule = re.search(r"\.weather__title:focus-visible([^{]*)\{([^}]*)\}", css)
        self.assertIsNotNone(rule)
        self.assertIn(":not([data-pointer-focus])", rule.group(1))
        self.assertIn("outline: 2px solid var(--focus)", rule.group(2))
        tiempo = read("js/tiempo.js")
        self.assertIn("id: 'weather-title', class: 'weather__title', tabindex: '-1'", tiempo)



class LemaTest(unittest.TestCase):
    """El lema no dice «hoy»: la web cubre hoy, mañana, el finde y «Planes» (SPECS §12, 16-12-2026)."""

    def test_tagline(self) -> None:
        es, eu = strings("es"), strings("eu")
        self.assertEqual(es["app.tagline"], "Qué hacer en Bilbao")
        self.assertEqual(es["footer.tagline"], es["app.tagline"])
        self.assertEqual(eu["app.tagline"], {"texto": "Zer egin Bilbon", "_revisar": True})
        self.assertEqual(eu["footer.tagline"], eu["app.tagline"])
        self.assertIn("<title>Agenda Botxera — Qué hacer en Bilbao</title>", read("index.html"))

    def test_no_old_tagline(self) -> None:
        for name in ("index.html", "manifest.webmanifest", "i18n/es.json", "i18n/eu.json"):
            text = read(name).lower()
            self.assertNotIn("hacer hoy", text, name)
            self.assertNotIn("egin gaur", text, name)


class HorarioEuskeraTest(unittest.TestCase):
    """El horario de KulturKlik sale en euskera con la interfaz en euskera y en castellano en el resto (SPECS §12, 19-12-2026)."""

    def test_hour_text_solo_cambia_en_euskera(self) -> None:
        i18n = read("js/i18n.js")
        body = i18n[i18n.index("export function hourText("):]
        body = body[: body.index("\n}\n") + 3]
        self.assertIn("if (getLang() === 'eu' && event.hora_texto_eu) return { text: event.hora_texto_eu, lang: 'eu' };", body)
        self.assertIn("if (event.hora_texto) return { text: event.hora_texto, lang: 'es' };", body)
        self.assertIn("if (event.hora_texto_eu) return { text: event.hora_texto_eu, lang: 'eu' };", body)
        self.assertIn("return null;", body)

    def test_tarjeta_usa_el_horario_por_idioma(self) -> None:
        render = read("js/render.js")
        self.assertRegex(render, r"import \{[^}]*\bhourText\b[^}]*\} from './i18n\.js\?v=\d+';")
        body = render[render.index("function cardTime("):]
        body = body[: body.index("\n}\n") + 3]
        self.assertIn("const hour = hourText(event);", body)
        self.assertIn("timeNote(hour?.text, times[0])", body)
        self.assertIn("lang: langIfOther(hour.lang)", body)
        self.assertNotIn("langIfOther('es')", body)

    def test_ficha_y_calendario_usan_el_horario_por_idioma(self) -> None:
        detail = read("js/detail.js")
        self.assertRegex(detail, r"import \{[^}]*\bhourText\b[^}]*\} from './i18n\.js\?v=\d+';")
        render = detail[detail.index("export function renderDetail("):]
        self.assertIn("const hour = hourText(event);", render)
        self.assertIn("h('span', { lang: langIfOther(hour.lang) }, hour.text)", render)
        self.assertNotIn("langIfOther('es')", render)
        app = read("js/app.js")
        self.assertRegex(app, r"import \{[^}]*\bhourText\b[^}]*\} from './i18n\.js\?v=\d+';")
        calendar = app[app.index("function addToCalendar("):]
        calendar = calendar[: calendar.index("\n}\n") + 3]
        self.assertIn("const hour = hourText(event);", calendar)
        self.assertIn("t('ics.schedule', { hora: hour.text })", calendar)
