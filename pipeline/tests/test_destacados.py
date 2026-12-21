"""«Destacado hoy»: citas, elección, correcciones y modelo (SPECS §3.8, §4.4, §4.5)."""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
import featured  # noqa: E402
from _support import without_step_summary  # noqa: E402
from corrections import CorrectionsError, parse_corrections  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
IMG = "https://opendata.euskadi.eus/contenidos/evento/1/es_def/images/foto.jpg"


def cita(cid="santo-tomas", titulos=("Santo Tomás", "San Tomas"), ventanas=(("12-21", "12-21"),), excluir=()):
    data = {"citas": [{"id": cid, "nombre": {"es": f"Cita {cid}", "eu": f"{cid} hitzordua"},
                       "cuando": [{"desde": a, "hasta": b} for a, b in ventanas],
                       "titulos": list(titulos), **({"excluir": list(excluir)} if excluir else {})}]}
    return featured.parse_citas(json.dumps(data))


def event(eid, title, inicio, fin=None, title_eu=None, **extra):
    return {"id": eid, "titulo": {"es": title, "eu": title_eu or title}, "inicio": inicio, "fin": fin or inicio,
            "permanente": False, "estado": None, "imagenes": [], **extra}


class MatchTest(unittest.TestCase):
    def test_santo_tomas_on_the_day_and_not_the_day_before(self):
        citas = cita()
        e = event("2026111111230683", "Programa Santo Tomás 2026 en Bilbao", "2026-12-21",
                  title_eu="San Tomas 2026 Bilbon: egitaraua", imagenes=[IMG, IMG + "2"])
        chosen = featured.mark_featured([e], citas, date(2026, 12, 21))
        self.assertEqual(chosen, [("santo-tomas", "2026111111230683")])
        self.assertEqual(e["destacado"], {"cita": "santo-tomas",
                                          "nombre": {"es": "Cita santo-tomas", "eu": "santo-tomas hitzordua"},
                                          "dias": ["2026-12-21"]})
        self.assertEqual(e["imagen"], IMG)

        before = event("1", "Programa Santo Tomás 2026 en Bilbao", "2026-12-20")
        self.assertEqual(featured.mark_featured([before], citas, date(2026, 12, 20)), [])
        self.assertNotIn("destacado", before)
        self.assertNotIn("imagen", before)

    def test_not_outside_the_window(self):
        e = event("1", "Concierto en la iglesia de Santo Tomás", "2027-05-10")
        self.assertEqual(featured.mark_featured([e], cita(), date(2027, 5, 10)), [])
        self.assertNotIn("destacado", e)

    def test_only_days_inside_the_window_and_from_today(self):
        e = event("1", "Olentzero eta Mari Domingi", "2026-12-20", "2026-12-26", imagenes=[])
        featured.mark_featured([e], cita("olentzero", ["Olentzero"], [("12-23", "12-24")]), date(2026, 12, 21))
        self.assertEqual(e["destacado"]["dias"], ["2026-12-23", "2026-12-24"])
        self.assertIsNone(e["imagen"])
        featured.mark_featured([e], cita("olentzero", ["Olentzero"], [("12-23", "12-24")]), date(2026, 12, 24))
        self.assertEqual(e["destacado"]["dias"], ["2026-12-24"])

    def test_window_across_the_new_year(self):
        citas = cita("navidad", ["Navidad"], [("12-21", "01-05")])
        for day, expected in (("2026-12-20", False), ("2026-12-31", True), ("2027-01-01", True),
                              ("2027-01-05", True), ("2027-01-06", False)):
            with self.subTest(day=day):
                e = event("1", "Navidad en Bilbao", day)
                featured.mark_featured([e], citas, date.fromisoformat(day))
                self.assertEqual("destacado" in e, expected)
        e = event("1", "Navidad en Bilbao", "2026-12-30", "2027-01-08")
        featured.mark_featured([e], citas, date(2026, 12, 30))
        self.assertEqual(e["destacado"]["dias"],
                         ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04", "2027-01-05"])

    def test_whole_words_only(self):
        citas = cita("fant", ["FANT"], [("05-01", "05-31")])
        no = event("1", "Ciclo de cine de fantasía", "2027-05-10")
        yes = event("2", "FANT 33: Sesión inaugural", "2027-05-10")
        featured.mark_featured([no, yes], citas, date(2027, 5, 10))
        self.assertNotIn("destacado", no)
        self.assertEqual(yes["destacado"]["cita"], "fant")
        # Sin acentos ni mayúsculas, y los guiones cuentan como espacio.
        self.assertTrue(featured.is_candidate_title(cita("m", ["Musika-Música"])[0], [featured.words("MUSIKA MUSICA 2027")]))

    def test_exclude_words(self):
        citas = cita("blues", ["Bilbao Blues"], [("07-01", "07-31")], excluir=["concurso"])
        e = event("1", "Concurso de bandas Bilbao Blues", "2027-07-10")
        featured.mark_featured([e], citas, date(2027, 7, 10))
        self.assertNotIn("destacado", e)

    def test_one_per_day_and_order_of_preference(self):
        citas = cita("olentzero", ["Olentzero"], [("12-23", "12-24")])
        today = date(2026, 12, 23)
        # 1. «programa» o «egitaraua» en el título
        a = event("9", "Taller de Olentzero", "2026-12-20", "2026-12-24")
        b = event("8", "Olentzero 2026: egitaraua", "2026-12-23")
        featured.mark_featured([a, b], citas, today)
        self.assertEqual(b["destacado"]["dias"], ["2026-12-23"])
        self.assertEqual(a["destacado"]["dias"], ["2026-12-24"])  # el 24, «b» ya no está
        # 2. el de más días (y ese gana el 24, cuando es el único)
        c = event("7", "Olentzero", "2026-12-23")
        featured.mark_featured([a, c], citas, today)
        self.assertEqual(a["destacado"]["dias"], ["2026-12-23", "2026-12-24"])
        self.assertNotIn("destacado", c)
        # 3. el de título más corto; 4. el de id menor
        d = event("6", "Olentzero en Deusto", "2026-12-23")
        e = event("5", "Olentzero en Deustu", "2026-12-23")
        featured.mark_featured([c, d, e], citas, today)
        self.assertEqual([x["id"] for x in (c, d, e) if "destacado" in x], ["7"])
        featured.mark_featured([d, e], citas, today)
        self.assertEqual([x["id"] for x in (d, e) if "destacado" in x], ["5"])

    def test_skips_permanent_cancelled_and_vetoed(self):
        citas = cita()
        today = date(2026, 12, 21)
        perm = event("1", "Santo Tomás", "2026-11-01", "2027-01-31", permanente=True)
        cancelled = event("2", "Santo Tomás", "2026-12-21", estado="cancelado")
        vetoed = event("3", "Santo Tomás", "2026-12-21")
        good = event("4", "Feria de Santo Tomás en Bilbao", "2026-12-21")
        chosen = featured.mark_featured([perm, cancelled, vetoed, good], citas, today, frozenset({"3"}))
        self.assertEqual(chosen, [("santo-tomas", "4")])

    def test_never_creates_events_and_clears_old_marks(self):
        old = event("1", "Concierto", "2026-12-21", destacado={"cita": "x"}, imagen=IMG)
        events = [old]
        self.assertEqual(featured.mark_featured(events, cita(), date(2026, 12, 21)), [])
        self.assertEqual(len(events), 1)
        self.assertNotIn("destacado", old)
        self.assertNotIn("imagen", old)


class LoadTest(unittest.TestCase):
    def test_invalid_json_and_shapes(self):
        cases = {
            "{no es json": "no es JSON válido",
            '{"citas": {}}': "«citas» debe ser una lista",
            '{"citas": [{"id": "Mal Id"}]}': "id",
            '{"citas": [{"id": "a", "nombre": {"es": "A"}}]}': "nombre",
            '{"citas": [{"id": "a", "nombre": {"es": "A", "eu": "A"}, "cuando": [{"desde": "13-01", "hasta": "12-01"}], "titulos": ["a"]}]}': "no existe",
            '{"citas": [{"id": "a", "nombre": {"es": "A", "eu": "A"}, "cuando": [{"desde": "1-1", "hasta": "12-01"}], "titulos": ["a"]}]}': "MM-DD",
            '{"citas": [{"id": "a", "nombre": {"es": "A", "eu": "A"}, "cuando": [{"desde": "01-01", "hasta": "12-01"}], "titulos": []}]}': "titulos",
        }
        for raw, message in cases.items():
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(ValueError, message):
                    featured.parse_citas(raw)

    def test_name_in_four_languages_but_agenda_stays_bilingual(self):
        # en y fr solo los usa Planes: el evento de la agenda lleva el nombre {es, eu} (§4.4).
        raw = json.dumps({"citas": [{"id": "a", "nombre": {"es": "A", "eu": "B", "en": "C", "fr": "D"},
                                     "cuando": [{"desde": "12-21", "hasta": "12-21"}], "titulos": ["Azoka"]}]})
        citas = featured.parse_citas(raw)
        self.assertEqual(citas[0].nombre, {"es": "A", "eu": "B"})
        e = event("1", "Azoka", "2026-12-21")
        featured.mark_featured([e], citas, date(2026, 12, 21))
        self.assertEqual(e["destacado"]["nombre"], {"es": "A", "eu": "B"})
        for name in ({"es": "A", "en": "C"}, {"es": "A", "eu": "B", "de": "E"}):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "nombre"):
                featured.parse_citas(raw.replace('{"es": "A", "eu": "B", "en": "C", "fr": "D"}', json.dumps(name)))

    def test_invalid_file_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "destacados.json"
            bad.write_text("{no es json", encoding="utf-8")
            out = Path(tmp) / "agenda.json"
            log = io.StringIO()
            with without_step_summary(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(log):
                code = build_data.main(["--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", "", "--json", "",
                                        "--json-eu", "", "--kulturklik", "", "--geobilbao", "",
                                        "--geocache", str(Path(tmp) / "geocache.json"),
                                        "--destacados", str(bad), "--out", str(out), "--offline",
                                        "--today", "2026-12-10"])
            self.assertEqual(code, 1)
            self.assertFalse(out.exists())
            self.assertIn("Destacados: destacados.json no es JSON válido", log.getvalue())

    def test_repository_file_is_valid(self):
        citas = featured.load_citas(ROOT / "data" / "destacados.json")
        ids = [c.id for c in citas]
        for cid in ("reyes", "santo-tomas", "olentzero", "fant", "aste-nagusia", "zinebi"):
            self.assertIn(cid, ids)
        santo = next(c for c in citas if c.id == "santo-tomas")
        self.assertTrue(santo.in_window(date(2026, 12, 21)))
        self.assertFalse(santo.in_window(date(2026, 12, 20)))


class CorrectionsTest(unittest.TestCase):
    IDS = {"sala-bbk"}

    def test_destacado_false_removes_a_false_positive(self):
        corrections = parse_corrections(json.dumps({"destacado": [
            {"evento": "1", "titulo": "Misa de Santo Tomás", "destacado": False},
            {"evento": "no-sale", "titulo": "Viejo", "destacado": False},
        ]}), self.IDS)
        events = [event("1", "Misa de Santo Tomás", "2026-12-21"), event("2", "Santo Tomás en el Arenal", "2026-12-21")]
        report = build_data.Report()
        build_data.mark_featured(events, report, cita(), date(2026, 12, 21), corrections)
        self.assertNotIn("destacado", events[0])
        self.assertEqual(events[1]["destacado"]["cita"], "santo-tomas")
        self.assertEqual(report.featured, [("santo-tomas", "2")])
        self.assertEqual(report.featured_corrections_applied, ["Misa de Santo Tomás"])
        self.assertEqual(report.featured_corrections_stale, [("no-sale", "Viejo")])
        self.assertIn("- Destacados: 1 (santo-tomas → 2)", report.lines())

    def test_only_false_is_allowed(self):
        for value in (True, "no", None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(CorrectionsError, "solo admite false"):
                    parse_corrections(json.dumps({"destacado": [{"evento": "1", "destacado": value}]}), self.IDS)
        with self.assertRaisesRegex(CorrectionsError, "solo admite false"):
            parse_corrections(json.dumps({"destacado": [{"evento": "1"}]}), self.IDS)
        with self.assertRaisesRegex(CorrectionsError, "repetido"):
            parse_corrections(json.dumps({"destacado": [{"evento": "1", "destacado": False}] * 2}), self.IDS)

    def test_repository_file_is_valid(self):
        places = json.loads((ROOT / "data" / "lugares.json").read_text(encoding="utf-8"))["lugares"]
        corrections = parse_corrections((ROOT / "data" / "correcciones.json").read_text(encoding="utf-8"),
                                        {p["id"] for p in places})
        self.assertIsInstance(corrections.destacado, dict)


class SchemaTest(unittest.TestCase):
    def agenda(self, **extra):
        return {"version": build_data.SCHEMA_VERSION, "generado": "2026-12-21T12:00:00+01:00",
                "fecha_feed": "2026-12-21", "fuente": {}, "eventos": [{
                    "id": "1", "categoria": "fiestas", "titulo": {"es": "a", "eu": "a"},
                    "enlaces": {"es": [], "eu": []}, "inicio": "2026-12-21", "fin": "2026-12-21",
                    "fuente": "kulturklik", "imagenes": [], "con_ninos": False, **extra}]}

    def test_optional_and_valid(self):
        self.assertEqual(build_data.validate_agenda(self.agenda()), [])
        ok = {"destacado": {"cita": "santo-tomas", "nombre": {"es": "Feria", "eu": "Azoka"}, "dias": ["2026-12-21"]}}
        self.assertEqual(build_data.validate_agenda(self.agenda(**ok, imagen=IMG)), [])
        self.assertEqual(build_data.validate_agenda(self.agenda(**ok, imagen=None)), [])

    def test_invalid_shapes(self):
        bad_featured = [
            None, "santo-tomas", {"cita": "a", "nombre": {"es": "A"}, "dias": ["2026-12-21"]},
            {"cita": "a", "nombre": {"es": "A", "eu": "A"}, "dias": []},
            {"cita": "a", "nombre": {"es": "A", "eu": "A"}, "dias": ["21-12-2026"]},
            {"cita": "", "nombre": {"es": "A", "eu": "A"}, "dias": ["2026-12-21"]},
        ]
        for value in bad_featured:
            with self.subTest(destacado=value):
                self.assertTrue(any("destacado" in e for e in build_data.validate_agenda(self.agenda(destacado=value))))
        for value in ("https://example.com/foto.jpg", 3):
            with self.subTest(imagen=value):
                self.assertTrue(any("imagen" in e for e in build_data.validate_agenda(self.agenda(imagen=value))))

    def test_index_carries_featured_and_image(self):
        agenda = self.agenda(destacado={"cita": "a", "nombre": {"es": "A", "eu": "A"}, "dias": ["2026-12-21"]},
                             imagen=IMG, imagenes=[IMG])
        index, details = build_data.split_agenda(copy.deepcopy(agenda))
        self.assertEqual(index["eventos"][0]["imagen"], IMG)
        self.assertIn("destacado", index["eventos"][0])
        self.assertNotIn("imagenes", index["eventos"][0])
        self.assertEqual(details["1"]["imagenes"], [IMG])

    def test_fixtures_build_logs_featured_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            log = io.StringIO()
            with without_step_summary(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(log):
                code = build_data.main([
                    "--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", str(FIXTURES / "AgendaMunicipal_eu.xml"),
                    "--json", str(FIXTURES / "EventosInfoBilbao.json"), "--json-eu", str(FIXTURES / "EventosInfoBilbao_eu.json"),
                    "--kulturklik", str(FIXTURES / "kulturklik"), "--geobilbao", str(FIXTURES / "geobilbao" / "Eventos.json"),
                    "--geocache", str(Path(tmp) / "geocache.json"), "--out", str(out), "--offline", "--today", "2026-12-10"])
            self.assertEqual(code, 0)
            self.assertIn("- Destacados: ", log.getvalue())
            self.assertEqual(build_data.validate_agenda(build_data.load_agenda(out)), [])


if __name__ == "__main__":
    unittest.main()
