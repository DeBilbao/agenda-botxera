"""Marca «Con niños»: regla, datos, correcciones y modelo (SPECS §3.7, §4.4, §4.5)."""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
from _support import without_step_summary  # noqa: E402
from corrections import CorrectionsError, parse_corrections  # noqa: E402
from normalize import (  # noqa: E402
    KIDS_REASON_CATEGORY,
    KIDS_REASON_CORRECTION,
    KIDS_REASON_DESCRIPTION,
    KIDS_REASON_PROGRAMS,
    KIDS_REASON_TITLE,
    is_for_children,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PROGRAMS = ("Zinetxiki", "ABAO Txiki", "Panpin Dantza", "Gabonak Arte", "Ene Kantak")


class RuleTest(unittest.TestCase):
    def test_true_cases_from_the_brief(self):
        cases = [
            ("Zinetxiki 2026: Sesión Oficial", "", "cine", KIDS_REASON_TITLE, ""),
            ('Gabonak Arte 2026: Cuentacuentos: "BEGIRA"', "", "teatro-danza", KIDS_REASON_TITLE, "2-3 años"),
            ('ABAO TXIKI: "Ali Babá y los 40 ladrones"', "", "teatro-danza", KIDS_REASON_TITLE, ""),
            ('Festival de Títeres Panpin Dantza 2026: "Libre"', "", "teatro-danza", KIDS_REASON_TITLE, ""),
            ('"Neguko haur jaia Olentzero eta Mari Domingirekin"', "", "fiestas", KIDS_REASON_TITLE, ""),
            ("Psicomotricidad y Expresión Corporal (0-3 años)", "", "otros", KIDS_REASON_TITLE, ""),
            ("Talleres de Navidad en Euskal Museoa Bilbao", "", "otros", KIDS_REASON_DESCRIPTION, "de 4 a 10 años"),
        ]
        for title, title_eu, category, reason, desc in cases:
            with self.subTest(title=title):
                self.assertEqual(is_for_children(title, title_eu, desc, category), (True, reason))

    def test_false_cases_from_the_brief(self):
        cases = [
            ('CANDLELIGHT Bilbao: "Queen VS. ABBA"', "a partir de 8 años", "musica"),
            ('"STRAUSS GALA: 200 años de música y elegancia vienesa"', "para toda la familia", "musica"),
            ('Dakris, El Mago Invisible: "Tempo"', "magia e ilusionismo", "teatro-danza"),
            ("Premio Literario Infantil y Juvenil BizkaIdatz Txikia 2026", "dirigido a niños", "otros"),
            ('Presentación de libro: "Gracias, la siguiente"', "escribió cuentos infantiles en su biografía", "conferencias"),
            ('Navidad 2026-2027 en Euskalduna: "TR3S EN CASA"', "fiestas infantiles en el argumento", "teatro-danza"),
            ('Banda Municipal de Música de Bilbao 2026/27: "Caminos"', "coro infantil", "musica"),
        ]
        for title, desc, category in cases:
            with self.subTest(title=title):
                self.assertEqual(is_for_children(title, "", desc, category), (False, None))

    def test_category_comes_first(self):
        self.assertEqual(is_for_children("Visitas guiadas al Ayuntamiento", "", "", "infantiles", PROGRAMS),
                         (True, KIDS_REASON_CATEGORY))

    def test_euskera_and_age_ranges(self):
        self.assertEqual(is_for_children("", "Haurrentzako ekitaldia", "", "otros")[0], True)
        self.assertEqual(is_for_children("Festival (4-6 urte)", "", "", "otros")[0], True)
        self.assertEqual(is_for_children("Taller", "", "entre 3 y 6 años", "otros")[0], True)
        self.assertEqual(is_for_children("Taller", "", "4-6 urte", "otros")[0], True)
        # Edad mínima o fuera de la franja 0-12: no se marca.
        self.assertEqual(is_for_children("Taller", "", "a partir de 8 años", "otros")[0], False)
        self.assertEqual(is_for_children("Taller", "", "18 urtetik gora", "otros")[0], False)
        self.assertEqual(is_for_children("Jóvenes (14-17 años)", "", "", "otros")[0], False)
        # «txiki» solo como palabra o al final, no dentro de otra palabra.
        self.assertEqual(is_for_children("Obra txikia", "", "", "otros")[0], False)
        self.assertEqual(is_for_children("Espectáculo txiki", "", "", "otros")[0], True)

    def test_programs_and_veto(self):
        title = 'Navidad 2026-2027 en Euskalduna: Ene Kantak: "Amagoia Dragoia"'
        self.assertEqual(is_for_children(title, title, "", "teatro-danza"), (False, None))
        self.assertEqual(is_for_children(title, title, "", "teatro-danza", PROGRAMS),
                         (True, KIDS_REASON_PROGRAMS))
        # El veto manda incluso sobre la categoría y la lista de programas.
        veto = 'Egitaraua: Zinetxiki (Premio del público)'
        self.assertEqual(is_for_children(veto, "", "dirigido a familias", "infantiles", PROGRAMS), (False, None))
        self.assertEqual(is_for_children("Concurso de cuentacuentos", "", "", "otros")[0], False)
        self.assertEqual(is_for_children("Kontakizun lehiaketa: Haur", "", "", "otros")[0], False)

    def test_description_ignores_loose_words(self):
        for desc in ("en el seno de una familia", "para todos los públicos", "guztientzat da",
                     "coro infantil", "actividades para niños", "nino suelto"):
            with self.subTest(desc=desc):
                self.assertEqual(is_for_children("Espectáculo", "", desc, "otros")[0], False)
        self.assertEqual(is_for_children("Espectáculo", "", "actividad familiar", "otros")[0], True)
        self.assertEqual(is_for_children("Espectáculo", "", "dirigida al público infantil", "otros")[0], True)


class BuildModelTest(unittest.TestCase):
    def test_fixtures_have_boolean_con_ninos_and_valid_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            args = [
                "--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", str(FIXTURES / "AgendaMunicipal_eu.xml"),
                "--json", str(FIXTURES / "EventosInfoBilbao.json"), "--json-eu", str(FIXTURES / "EventosInfoBilbao_eu.json"),
                "--kulturklik", str(FIXTURES / "kulturklik"), "--geobilbao", str(FIXTURES / "geobilbao" / "Eventos.json"),
                "--geocache", str(Path(tmp) / "geocache.json"), "--correcciones", str(Path(tmp) / "no-hay.json"),
                "--out", str(out), "--offline", "--today", "2026-12-10",
            ]
            log = io.StringIO()
            with without_step_summary(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(log):
                self.assertEqual(build_data.main(args), 0)
            index = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(index["eventos"])
            for event in index["eventos"]:
                self.assertIn("con_ninos", event)
                self.assertIsInstance(event["con_ninos"], bool)
            agenda = build_data.load_agenda(out)
            self.assertEqual(build_data.validate_agenda(agenda), [])
            self.assertIn("- Con niños: ", log.getvalue())
            self.assertTrue(any(e["con_ninos"] for e in agenda["eventos"]))

    def test_validation_rejects_non_boolean_and_accepts_old_agenda(self):
        agenda = {"version": build_data.SCHEMA_VERSION, "generado": "2026-12-10T12:00:00+01:00",
                  "fecha_feed": "2026-12-10", "fuente": {}, "eventos": [{
            "id": "1", "categoria": "musica", "titulo": {"es": "a", "eu": "a"}, "enlaces": {"es": [], "eu": []},
            "inicio": "2026-12-10", "fin": "2026-12-10", "fuente": "kulturklik", "imagenes": [],
            "con_ninos": True}]}
        self.assertEqual(build_data.validate_agenda(agenda), [])
        bad = copy.deepcopy(agenda)
        bad["eventos"][0]["con_ninos"] = "sí"
        self.assertTrue(any("con_ninos" in e for e in build_data.validate_agenda(bad)))
        bad["eventos"][0]["con_ninos"] = None
        self.assertTrue(any("con_ninos" in e for e in build_data.validate_agenda(bad)))
        old = copy.deepcopy(agenda)
        old["eventos"][0].pop("con_ninos")
        self.assertEqual(build_data.validate_agenda(old), [])


class CorrectionsTest(unittest.TestCase):
    IDS = {"sala-bbk"}

    def event(self, eid, title, category="otros", desc=None):
        return {"id": eid, "categoria": category, "titulo": {"es": title, "eu": title},
                "descripcion_html": {"es": desc, "eu": desc} if desc else None}

    def test_true_false_and_stale(self):
        corrections = parse_corrections(json.dumps({"con_ninos": [
            {"evento": "1", "titulo": "Concierto", "con_ninos": True},
            {"evento": "2", "titulo": "Cuentacuentos", "con_ninos": False},
            {"evento": "no-sale", "titulo": "Viejo", "con_ninos": True},
        ]}), self.IDS)
        events = [self.event("1", "Concierto", "musica"),
                  self.event("2", "Cuentacuentos", "otros")]
        report = build_data.Report()
        build_data.mark_children(events, report, corrections)
        self.assertTrue(events[0]["con_ninos"])
        self.assertFalse(events[1]["con_ninos"])
        self.assertEqual(report.kids_marked, 1)
        self.assertEqual(report.kids_reasons, {KIDS_REASON_CORRECTION: 1})
        self.assertEqual(report.kids_corrections_applied, [("Concierto", True), ("Cuentacuentos", False)])
        self.assertEqual(report.kids_corrections_stale, [("no-sale", "Viejo")])

    def test_non_boolean_is_an_error(self):
        for value in ("sí", 1, None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(CorrectionsError, "true o false"):
                    parse_corrections(json.dumps({"con_ninos": [{"evento": "1", "con_ninos": value}]}), self.IDS)
        with self.assertRaisesRegex(CorrectionsError, "sin «con_ninos»"):
            parse_corrections(json.dumps({"con_ninos": [{"evento": "1"}]}), self.IDS)

    def test_repository_files_are_valid(self):
        programs = build_data.load_children_programs(ROOT / "data" / "con_ninos.json")
        for name in ("Zinetxiki", "ABAO Txiki", "Panpin Dantza", "Gabonak Arte", "Ene Kantak"):
            self.assertIn(name, programs)
        places = json.loads((ROOT / "data" / "lugares.json").read_text(encoding="utf-8"))["lugares"]
        corrections = parse_corrections((ROOT / "data" / "correcciones.json").read_text(encoding="utf-8"),
                                        {p["id"] for p in places})
        self.assertEqual(corrections.con_ninos, {})


if __name__ == "__main__":
    unittest.main()
