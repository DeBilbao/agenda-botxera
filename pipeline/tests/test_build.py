"""Prueba de extremo a extremo con las muestras reales del 10-12-2026 (SPECS §8)."""

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
from _support import without_step_summary  # noqa: E402
from geocode import postcode_of  # noqa: E402,F401

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ES = str(FIXTURES / "AgendaMunicipal.xml")
EU = str(FIXTURES / "AgendaMunicipal_eu.xml")
JSON_ES = str(FIXTURES / "EventosInfoBilbao.json")
JSON_EU = str(FIXTURES / "EventosInfoBilbao_eu.json")


def run(*args: str, stderr: io.StringIO | None = None) -> int:
    # Sin red: si el test no indica otra cosa, solo el XML municipal (KulturKlik se prueba en test_merge.py)
    if "--kulturklik" not in args:
        args += ("--kulturklik", "")
    if "--geobilbao" not in args:  # los tests no salen a la red
        args += ("--geobilbao", "")
    with without_step_summary(), contextlib.redirect_stderr(stderr or io.StringIO()):
        return build_data.main(list(args))


class StepSummaryTest(unittest.TestCase):
    def test_build_tests_do_not_touch_github_step_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            summary.write_text("resumen real\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}):
                code = run("--es", ES, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU,
                           "--out", str(Path(tmp) / "agenda.json"), "--offline", "--today", "2026-12-10",
                           "--geocache", str(Path(tmp) / "geocache.json"),
                           "--correcciones", str(Path(tmp) / "no-hay.json"))
                self.assertEqual(os.environ["GITHUB_STEP_SUMMARY"], str(summary))
            self.assertEqual(code, 0)
            self.assertEqual(summary.read_text(encoding="utf-8"), "resumen real\n")


class BuildFixturesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "agenda.json"
        code = run("--es", ES, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU,
                   "--out", str(cls.out), "--offline", "--today", "2026-12-10",
                   "--geocache", str(Path(cls.tmp.name) / "geocache.json"))
        assert code == 0, code
        cls.agenda = build_data.load_agenda(cls.out)
        cls.events = cls.agenda["eventos"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def find(self, text: str) -> dict:
        matches = [e for e in self.events if text in e["titulo"]["es"]]
        self.assertEqual(len(matches), 1, text)
        return matches[0]

    def test_schema_is_valid(self):
        self.assertEqual(build_data.validate_agenda(self.agenda), [])
        self.assertEqual(self.agenda["fecha_feed"], "2026-12-10")
        self.assertEqual(self.agenda["fuente"]["licencia"], "CC BY 3.0 ES")

    def test_schema_rejects_unsafe_ids_and_invalid_root_fields(self):
        for value in ("../fuera", "", "a" * 65):
            with self.subTest(case="id", value=value):
                agenda = copy.deepcopy(self.agenda)
                agenda["eventos"][0]["id"] = value
                errors = build_data.validate_agenda(agenda)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("id no válido", errors[0])
        for key, value, expected in (("version", 999, "«version»"),
                                     ("generado", "no-ISO", "«generado»"),
                                     ("fecha_feed", "10/12/2026", "«fecha_feed»")):
            with self.subTest(case=key):
                agenda = copy.deepcopy(self.agenda)
                agenda[key] = value
                errors = build_data.validate_agenda(agenda)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(expected, errors[0])

    def test_schema_rejects_invalid_hour_text_fields_and_accepts_old_agenda(self):
        for name, value in (("hora_texto_eu", 5), ("hora_texto", ["21:00"])):
            with self.subTest(name=name):
                agenda = copy.deepcopy(self.agenda)
                agenda["eventos"][0][name] = value
                errors = build_data.validate_agenda(agenda)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"«{name}»", errors[0])
        old = copy.deepcopy(self.agenda)
        for event in old["eventos"]:
            event.pop("hora_texto_eu")
        self.assertEqual(build_data.validate_agenda(old), [])

    def test_29_events_without_duplicates_and_known_categories(self):
        self.assertEqual(len(self.events), 29)
        self.assertEqual(len({e["id"] for e in self.events}), 29)
        self.assertNotIn("otros", {e["categoria"] for e in self.events})
        for event in self.events:
            self.assertRegex(event["inicio"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertRegex(event["fin"], r"^\d{4}-\d{2}-\d{2}$")

    def test_postal_addresses_are_on_the_map(self):
        # SPECS §8: todos los eventos con dirección postal válida salen en el mapa.
        with_postcode = [e for e in self.events if e["direccion"] and postcode_of(e["direccion"]["es"])]
        self.assertGreater(len(with_postcode), 10)
        for event in with_postcode:
            self.assertIsNotNone(event["coords"], event["direccion"]["es"])

    def test_curated_place_sets_coords_and_district(self):
        museum = self.find("Ra Asensi")
        self.assertEqual(museum["coords"], [43.25803, -2.92185])
        self.assertEqual(museum["distrito"], "Ibaiondo")
        jazz = self.find("Jazz kontzertua")  # curado solo por nombre, sin dirección en el feed
        self.assertEqual(jazz["coords"], [43.25383, -2.92291])

    def test_place_verified_later_gets_coords(self):
        # Hika Ateneo estuvo sin verificar (coords null) hasta el 12-12 (SPECS §12). Los lugares
        # pendientes de curar se prueban en test_geocode (test_pending_curated_place_is_not_queried).
        jam = self.find("Jam session")
        self.assertEqual(jam["coords"], [43.2547, -2.92235])
        self.assertEqual(jam["distrito"], "Ibaiondo")

    def test_carryover_bug_not_reproduced(self):
        ra_asensi = self.find("Ra Asensi")
        self.assertIsNone(ra_asensi["descripcion_html"])
        self.assertEqual(ra_asensi["enlaces"], {"es": [], "eu": []})
        alkar = self.find("ALKAR")
        self.assertNotIn("Gabongune", json.dumps(alkar, ensure_ascii=False))

    def test_glued_title_fixed(self):
        event = self.find("Etzakit")
        self.assertEqual(event["titulo"]["es"], "Kontzertua. Etzakit.")
        self.assertEqual(event["lugar"]["es"], "Kafe Antzokia")
        self.assertIn("Christmas Tribute", self.find("Bublé")["titulo"]["es"])

    def test_broken_url_repaired(self):
        self.assertNotIn("bilbao.eushttp", json.dumps(self.agenda))
        gabongune = self.find("Gabongune")
        urls = [link["url"] for link in gabongune["enlaces"]["es"]]
        self.assertIn("http://www.bilbao.net/cs/Satellite?cid=1279172709971&language=es&pagename=Bilbaonet%2FPage%2FBIO_contenidoFinal", urls)

    def test_rich_observations_recovered_from_json(self):
        gabongune = self.find("Gabongune")
        self.assertIn("<ul><li><strong>Por internet:</strong>", gabongune["descripcion_html"]["es"])
        self.assertEqual(gabongune["enlaces"]["es"][0]["texto"], "Realizar inscripción on-line")
        self.assertEqual(gabongune["enlaces"]["eu"][0]["texto"], "On line izena ematea")

    def test_permanent_events(self):
        permanent = [e for e in self.events if e["permanente"]]
        self.assertEqual(len(permanent), 10)  # 8 de todo el año + 2 exposiciones
        for event in self.events:
            if event["inicio"] == "2026-01-01" and event["fin"] == "2026-12-31":
                self.assertTrue(event["permanente"], event["titulo"]["es"])
        self.assertFalse(self.find("Mormon")["permanente"])  # 27 días: no es permanente

    def test_bilingual_fields(self):
        caminantes = self.find("Red de Caminantes")
        self.assertEqual(caminantes["titulo"]["eu"], "Abenduko ibiltarien sarea")
        self.assertEqual(caminantes["organiza"]["eu"], "Osasun eta Kontsumo Saila")
        self.assertTrue(caminantes["ficha_url"]["eu"].count("language=eu"))
        self.assertEqual(caminantes["id_eu"], "1279251758712")
        kafe = self.find("Etzakit")
        self.assertEqual(kafe["direccion"]["eu"], "Kalea Done Bikendi 2 48001 Bilbao")

    def test_hours_and_legend(self):
        caminantes = self.find("Red de Caminantes")
        self.assertEqual((caminantes["hora_inicio"], caminantes["hora_fin"]), ("11:00", "13:00"))
        self.assertTrue(caminantes["gratuito"])
        self.assertEqual(caminantes["idioma"], "bilingue")
        self.assertIsNone(caminantes["distrito"])  # «Bilbao» no es un distrito
        buble = self.find("Bublé")
        self.assertEqual(buble["horas_dia"], {"2026-12-10": ["20:30"], "2026-12-11": ["19:30", "20:30"]})
        mormon = self.find("Mormon")
        self.assertIsNone(mormon["hora_texto"])

    def test_municipal_events_have_no_basque_hour(self):
        self.assertTrue(all(e["hora_texto_eu"] is None for e in self.events))

    def test_events_with_single_time_sorted_first(self):
        hours = [e["hora_inicio"] or "99:99" for e in self.events if not e["permanente"]]
        self.assertEqual(hours, sorted(hours))

    def test_output_is_deterministic(self):
        out2 = Path(self.tmp.name) / "otra" / "agenda.json"
        run("--es", ES, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU,
            "--out", str(out2), "--offline", "--today", "2026-12-10",
            "--geocache", str(Path(self.tmp.name) / "geocache2.json"))
        first = build_data.load_agenda(self.out)
        second = build_data.load_agenda(out2)
        first.pop("generado"), second.pop("generado")
        self.assertEqual(first, second)


class SafeguardsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "agenda.json"
        self.out.write_text('{"previo": true}', encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def assert_untouched(self):
        self.assertEqual(self.out.read_text(encoding="utf-8"), '{"previo": true}')

    def test_missing_es_feed_keeps_previous_file(self):
        code = run("--es", str(self.dir / "no-existe.xml"), "--eu", EU, "--json", "", "--json-eu", "",
                   "--out", str(self.out), "--today", "2026-12-10")
        self.assertEqual(code, 1)
        self.assert_untouched()

    def test_empty_es_feed_keeps_previous_file(self):
        empty = self.dir / "vacio.xml"
        empty.write_text("\r\n\r\n<?xml version='1.0' encoding='UTF-8'?><eventos></eventos>", encoding="utf-8")
        code = run("--es", str(empty), "--eu", EU, "--json", "", "--json-eu", "",
                   "--out", str(self.out), "--today", "2026-12-10")
        self.assertEqual(code, 1)
        self.assert_untouched()

    def test_broken_es_feed_keeps_previous_file(self):
        broken = self.dir / "roto.xml"
        broken.write_text("<html>Error 503</htm", encoding="utf-8")
        code = run("--es", str(broken), "--out", str(self.out), "--json", "", "--json-eu", "",
                   "--eu", "", "--today", "2026-12-10")
        self.assertEqual(code, 1)
        self.assert_untouched()

    def test_missing_or_broken_places_keeps_previous_file(self):
        places = self.dir / "lugares.json"
        for raw in (None, "{", '{"lugares": {}}'):
            with self.subTest(raw=raw):
                if raw is None:
                    places.unlink(missing_ok=True)
                else:
                    places.write_text(raw, encoding="utf-8")
                log = io.StringIO()
                code = run("--es", ES, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU,
                           "--out", str(self.out), "--offline", "--today", "2026-12-10",
                           "--lugares", str(places), "--geocache", str(self.dir / "geocache.json"),
                           stderr=log)
                self.assertEqual(code, 1)
                self.assert_untouched()
                self.assertIn("Lugares:", log.getvalue())
                self.assertIn("❌ No publicado", log.getvalue())

    def test_broken_cache_still_publishes_places_and_corrections(self):
        cache = self.dir / "geocache.json"
        cache.write_text("{rota", encoding="utf-8")
        corrections = self.dir / "correcciones.json"
        corrections.write_text(json.dumps({"lugar": [{
            "evento": "2026111600200181", "titulo": "Plot Twist", "lugar": "bbf",
        }]}), encoding="utf-8")
        log = io.StringIO()
        code = run("--es", ES, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU,
                   "--kulturklik", str(FIXTURES / "kulturklik"),
                   "--geobilbao", str(FIXTURES / "geobilbao" / "Eventos.json"),
                   "--out", str(self.out), "--offline", "--today", "2026-12-10",
                   "--geocache", str(cache), "--correcciones", str(corrections), stderr=log)
        self.assertEqual(code, 0)
        agenda = build_data.load_agenda(self.out)
        self.assertEqual(len(agenda["eventos"]), 372)
        museum = next(e for e in agenda["eventos"] if "Ra Asensi" in e["titulo"]["es"])
        self.assertEqual(museum["coords"], [43.25803, -2.92185])
        corrected = next(e for e in agenda["eventos"] if "Plot Twist" in e["titulo"]["es"])
        self.assertEqual(corrected["lugar"]["es"], "Bilbao Berrikuntza Faktoria (BBF)")
        self.assertIn("Caché de Nominatim:", log.getvalue())
        self.assertIn("Se continúa con la caché vacía", log.getvalue())
        self.assertIn("Correcciones: 1 aplicadas", log.getvalue())

    def test_eu_and_json_failures_still_publish_with_spanish_texts(self):
        missing = str(self.dir / "no-existe")
        code = run("--es", ES, "--eu", missing, "--json", missing, "--json-eu", missing,
                   "--out", str(self.out), "--offline", "--today", "2026-12-10")
        self.assertEqual(code, 0)
        agenda = build_data.load_agenda(self.out)
        self.assertEqual(len(agenda["eventos"]), 29)
        for event in agenda["eventos"]:
            self.assertEqual(event["titulo"]["es"], event["titulo"]["eu"])
            self.assertIsNone(event["id_eu"])

    def test_expired_events_are_dropped(self):
        code = run("--es", ES, "--eu", EU, "--json", "", "--json-eu", "",
                   "--out", str(self.out), "--offline", "--today", "2026-12-11")
        self.assertEqual(code, 0)
        agenda = build_data.load_agenda(self.out)
        self.assertTrue(all(e["fin"] >= "2026-12-11" for e in agenda["eventos"]))
        self.assertLess(len(agenda["eventos"]), 29)

    def test_leading_blank_lines_before_xml_declaration(self):
        padded = self.dir / "padded.xml"
        padded.write_bytes(b"\r\n\r\n  " + (FIXTURES / "AgendaMunicipal.xml").read_bytes())
        code = run("--es", str(padded), "--eu", "", "--json", "", "--json-eu", "",
                   "--out", str(self.out), "--offline", "--today", "2026-12-10")
        self.assertEqual(code, 0)



class SplitOutputTest(unittest.TestCase):
    """agenda.json = índice ligero; eventos/<id>.json = una ficha por evento (SPECS §4.4)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "agenda.json"
        self.details = self.dir / "eventos"
        self.details.mkdir()
        (self.details / "1111111111111.json").write_text("{}", encoding="utf-8")  # ficha de un evento que ya no está
        (self.details / "LEEME.txt").write_text("no se toca", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, es=ES) -> int:
        return run("--es", es, "--eu", EU, "--json", JSON_ES, "--json-eu", JSON_EU, "--out", str(self.out),
                   "--offline", "--today", "2026-12-10", "--geocache", str(self.dir / "geocache.json"))

    def test_index_and_one_detail_per_event(self):
        self.assertEqual(self.build(), 0)
        index = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(index["version"], 2)
        ids = {e["id"] for e in index["eventos"]}
        self.assertEqual(len(ids), 29)
        for event in index["eventos"]:
            self.assertFalse(set(build_data.DETAIL_FIELDS) & set(event), event["id"])
        self.assertEqual({p.stem for p in self.details.glob("*.json")}, ids)
        detail = json.loads((self.details / f"{next(iter(ids))}.json").read_text(encoding="utf-8"))
        self.assertEqual(set(detail), {"id", *build_data.DETAIL_FIELDS})

    def test_stale_details_are_removed_and_other_files_kept(self):
        self.assertEqual(self.build(), 0)
        self.assertFalse((self.details / "1111111111111.json").exists())
        self.assertTrue((self.details / "LEEME.txt").exists())

    def test_symlinked_stale_detail_is_rejected_before_writing(self):
        self.assertEqual(self.build(), 0)
        agenda = build_data.load_agenda(self.out)
        previous_index = self.out.read_bytes()
        outside = self.dir / "outside.json"
        outside.write_text("no se toca", encoding="utf-8")
        link = self.details / "enlace.json"
        link.symlink_to(outside)
        with self.assertRaises(ValueError):
            build_data.write_agenda(agenda, self.out)
        self.assertEqual(outside.read_text(encoding="utf-8"), "no se toca")
        self.assertEqual(self.out.read_bytes(), previous_index)
        self.assertTrue(link.is_symlink())

    def test_failed_run_touches_nothing(self):
        self.assertEqual(self.build(es=str(self.dir / "no-existe.xml")), 1)
        self.assertFalse(self.out.exists())
        self.assertTrue((self.details / "1111111111111.json").exists())

    def test_escaping_id_writes_nothing(self):
        self.assertEqual(self.build(), 0)
        agenda = build_data.load_agenda(self.out)
        agenda["eventos"][0]["id"] = "../fuera"
        target = self.dir / "salida"
        out = target / "agenda.json"
        with self.assertRaises(ValueError):
            build_data.write_agenda(agenda, out)
        self.assertFalse((target / "fuera.json").exists())
        self.assertFalse(target.exists(), "se validan todas las rutas antes de crear la carpeta")

    def test_round_trip(self):
        self.assertEqual(self.build(), 0)
        agenda = build_data.load_agenda(self.out)
        self.assertEqual(build_data.validate_agenda(agenda), [])
        index, details = build_data.split_agenda(agenda)
        self.assertEqual(index, json.loads(self.out.read_text(encoding="utf-8")))
        self.assertEqual(len(details), 29)


if __name__ == "__main__":
    unittest.main()
