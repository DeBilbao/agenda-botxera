"""Correcciones a mano por evento: data/correcciones.json (SPECS §4.5 y §12, 15-12-2026)."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
import geobilbao  # noqa: E402
from _support import without_step_summary  # noqa: E402
from corrections import CorrectionsError, PlaceCorrection, parse_corrections  # noqa: E402
from geocode import Geocoder, in_bilbao, load_places  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PERMITS = geobilbao.parse_permits((FIXTURES / "geobilbao" / "Eventos.json").read_bytes(), in_bilbao)
PLACES = {
    "lugares": [
        {"id": "sala-bbk", "nombre": "Sala BBK", "nombre_eu": "BBK Aretoa", "alias": [],
         "coords": [43.26189, -2.93082], "distrito": "Abando"},
        {"id": "bilborock", "nombre": "Bilborock", "alias": [], "coords": [43.25576, -2.92875], "distrito": "Ibaiondo"},
        {"id": "bbf", "nombre": "Bilbao Berrikuntza Faktoria (BBF)", "alias": ["Bilbao Berrikuntza Faktoria"],
         "coords": None, "distrito": "Abando"},
    ]
}
IDS = {p["id"] for p in PLACES["lugares"]}
REPOSITORY_CORRECTIONS = {
    "2026112610450357": "iglesia-san-francisco",
    "2026120113173927": "iglesia-san-francisco",
    "2026120113073891": "parroquia-rosario",
    "2026121010571529": "san-adrian-18",
    "2026081908113210": "santana-27",
    "2026040709334721": "santana-27",
    "2026102713403787": "santana-27",
    "2026102713275617": "santana-27",
}


def geocoder() -> Geocoder:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "lugares.json"
        path.write_text(json.dumps(PLACES), encoding="utf-8")
        return Geocoder(places=load_places(path), cache={}, offline=True)


def event(eid, title, *, start="2026-12-15", end=None, description=None, lugar=None, direccion=None, categoria="otros"):
    return {
        "id": eid, "fuente": "kulturklik", "categoria": categoria,
        "titulo": {"es": title, "eu": title},
        "descripcion_html": {"es": description, "eu": description} if description else None,
        "lugar": {"es": lugar, "eu": lugar} if lugar else None,
        "direccion": {"es": direccion, "eu": direccion} if direccion else None,
        "distrito": None, "coords": None, "inicio": start, "fin": end or start,
        "hora_texto": None, "hora_inicio": None, "hora_fin": None,
        **build_data._PLACE_FLAGS_DEFAULT,
    }


def fix(*items) -> dict[str, PlaceCorrection]:
    return parse_corrections(json.dumps({"lugar": [dict(zip(("evento", "lugar"), i)) for i in items]}), IDS)


def locate(events, corrections, permits=None):
    report = build_data.Report()
    build_data.locate_events(events, geocoder(), report, permits, corrections)
    return report


class ApplyTest(unittest.TestCase):
    def test_place_for_event_without_place(self):
        plot = event("2026111600200181", '"Plot Twist"')
        report = locate([plot], fix(("2026111600200181", "sala-bbk")))
        self.assertEqual(plot["lugar"], {"es": "Sala BBK", "eu": "BBK Aretoa"})
        self.assertEqual(plot["coords"], [43.26189, -2.93082])
        self.assertEqual(plot["distrito"], "Abando")
        self.assertFalse(plot["lugar_deducido"])
        self.assertFalse(plot["varios_lugares"])
        self.assertEqual(report.corrections_applied, [('"Plot Twist"', "Sala BBK")])
        self.assertEqual(report.corrections_stale, [])

    def test_place_without_coords_keeps_feed_address(self):
        plot = event("1", "Plot Twist", direccion="Calle Falsa 1")
        geo = geocoder()
        build_data.locate_events([plot], geo, build_data.Report(), None, fix(("1", "bbf")))
        self.assertEqual(plot["lugar"]["es"], "Bilbao Berrikuntza Faktoria (BBF)")
        self.assertEqual(plot["direccion"]["es"], "Calle Falsa 1")
        self.assertIsNone(plot["coords"])
        self.assertIn("Bilbao Berrikuntza Faktoria (BBF)", geo.unresolved)

    def test_null_removes_a_wrong_place(self):
        wrong = event("2", "Concierto", lugar="Bilborock", direccion="Muelle de la Merced 1")
        report = locate([wrong], fix(("2", None)))
        for key in ("lugar", "direccion", "coords", "distrito"):
            self.assertIsNone(wrong[key], key)
        self.assertFalse(wrong["lugar_deducido"])
        self.assertFalse(wrong["varios_lugares"])
        self.assertEqual(report.corrections_applied, [("Concierto", "sin lugar")])

    def test_null_skips_deduction(self):
        named = event("3", "Concierto en Bilborock")
        report = locate([named], fix(("3", None)))
        self.assertIsNone(named["lugar"])
        self.assertEqual(report.deduced, [])

    def test_correction_beats_deduction(self):
        named = event("4", "Concierto en Bilborock")
        report = locate([named], fix(("4", "sala-bbk")))
        self.assertEqual(named["lugar"]["es"], "Sala BBK")
        self.assertFalse(named["lugar_deducido"])
        self.assertEqual(report.deduced, [])

    def test_correction_beats_alias_of_feed(self):
        feed = event("5", "Concierto", lugar="Bilborock")
        locate([feed], fix(("5", "sala-bbk")))
        self.assertEqual(feed["coords"], [43.26189, -2.93082])

    def test_correction_beats_geobilbao(self):
        # Sin corrección, GeoBilbao lo ubica en Muelle Campa de los Ingleses (test_geobilbao)
        plain = event("6", "Musika Berria", start="2026-12-29", end="2026-12-31")
        locate([plain], {}, PERMITS)
        self.assertEqual(plain["lugar"]["es"], "Muelle Campa de los Ingleses")
        corrected = event("6", "Musika Berria", start="2026-12-29", end="2026-12-31")
        report = locate([corrected], fix(("6", None)), PERMITS)
        self.assertIsNone(corrected["lugar"])
        self.assertEqual(report.geobilbao_placed, [])

    def test_others_untouched_and_stale_reported(self):
        other = event("7", "Concierto en Bilborock")
        report = locate([other], fix(("no-sale", "bbf")))
        self.assertEqual(other["lugar"]["es"], "Bilborock")
        self.assertTrue(other["lugar_deducido"])
        self.assertEqual(report.corrections_applied, [])
        self.assertEqual(report.corrections_stale, [("no-sale", "")])
        report.corrections_loaded = True
        self.assertIn("- Correcciones caducadas (el evento ya no sale; bórralas a mano de data/correcciones.json): 1",
                      report.lines())


class ValidationTest(unittest.TestCase):
    def test_unknown_place(self):
        with self.assertRaisesRegex(CorrectionsError, "no existe"):
            fix(("1", "uribitarte3"))

    def test_repeated_event(self):
        with self.assertRaisesRegex(CorrectionsError, "repetido"):
            fix(("1", "bbf"), ("1", None))

    def test_malformed_json(self):
        with self.assertRaisesRegex(CorrectionsError, "JSON"):
            parse_corrections('{"lugar": [', IDS)

    def test_missing_place_key(self):
        with self.assertRaisesRegex(CorrectionsError, "sin «lugar»"):
            parse_corrections(json.dumps({"lugar": [{"evento": "1"}]}), IDS)

    def test_repository_file_is_valid(self):
        places = json.loads((ROOT / "data" / "lugares.json").read_text(encoding="utf-8"))["lugares"]
        corrections = parse_corrections((ROOT / "data" / "correcciones.json").read_text(encoding="utf-8"),
                                        {p["id"] for p in places})
        self.assertEqual({eid: correction.lugar for eid, correction in corrections.items()}, REPOSITORY_CORRECTIONS)
        self.assertNotIn("2026111600200181", corrections, "Plot Twist ya no necesita la corrección caducada")


class MainTest(unittest.TestCase):
    """build_data.main con las fixtures, que incluyen «Plot Twist» y los eventos corregidos."""

    def run_main(self, corrections: Path, out: Path) -> tuple[int, str]:
        args = [
            "--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", str(FIXTURES / "AgendaMunicipal_eu.xml"),
            "--json", str(FIXTURES / "EventosInfoBilbao.json"), "--json-eu", str(FIXTURES / "EventosInfoBilbao_eu.json"),
            "--kulturklik", str(FIXTURES / "kulturklik"), "--geobilbao", str(FIXTURES / "geobilbao" / "Eventos.json"),
            "--geocache", str(out.parent / "geocache.json"), "--correcciones", str(corrections),
            "--out", str(out), "--offline", "--today", "2026-12-10",
        ]
        log = io.StringIO()  # el resumen va a stderr
        with without_step_summary(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(log):
            code = build_data.main(args)
        return code, log.getvalue()

    def test_repository_corrections_and_removed_plot_twist(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            code, log = self.run_main(ROOT / "data" / "correcciones.json", out)
            self.assertEqual(code, 0)
            self.assertIn("- Correcciones: 8 aplicadas", log)
            self.assertNotIn("Correcciones caducadas", log)
            events = {e["id"]: e for e in json.loads(out.read_text(encoding="utf-8"))["eventos"]}
            places = {p["id"]: p for p in json.loads((ROOT / "data" / "lugares.json").read_text(encoding="utf-8"))["lugares"]}
            for eid, place_id in REPOSITORY_CORRECTIONS.items():
                with self.subTest(evento=eid):
                    corrected = events[eid]
                    self.assertEqual(corrected["lugar"]["es"], places[place_id]["nombre"])
                    self.assertEqual(corrected["coords"], places[place_id]["coords"])
                    self.assertEqual(corrected["distrito"], places[place_id]["distrito"])
                    self.assertFalse(corrected["lugar_deducido"])
            plot = events["2026111600200181"]
            self.assertIsNone(plot["lugar"])
            self.assertFalse(plot["lugar_deducido"])

    def test_stale_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            stale = Path(tmp) / "correcciones.json"
            stale.write_text(json.dumps({"lugar": [{"evento": "no-sale", "titulo": "Viejo", "lugar": None}]}), encoding="utf-8")
            code, log = self.run_main(stale, out)
            self.assertEqual(code, 0)
            self.assertIn("- Correcciones: 0 aplicadas", log)
            self.assertIn("  - no-sale «Viejo»", log)

            code, log = self.run_main(Path(tmp) / "no-hay.json", out)
            self.assertEqual(code, 0)
            self.assertNotIn("Correcciones", log)

            stale.write_text(json.dumps({"lugar": [{"evento": "1", "lugar": "no-existe"}]}), encoding="utf-8")
            out.unlink()
            code, log = self.run_main(stale, out)
            self.assertEqual(code, 1)
            self.assertIn("apunta a un lugar que no existe", log)
            self.assertFalse(out.exists())

if __name__ == "__main__":
    unittest.main()
