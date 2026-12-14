"""Importación de los Imprescindibles (pipeline/tools/importar_imprescindibles.py)."""

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import importar_imprescindibles as imp  # noqa: E402

FIXTURE = ROOT / "pipeline" / "tests" / "fixtures" / "imprescindibles" / "lugares_interes_turistico.rdf"
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=ZoneInfo("Europe/Madrid"))
PLACES = {"lugares": [{"id": "guggenheim", "nombre": "Museo Guggenheim Bilbao", "coords": [43.26843, -2.93406]}]}


def entry(**extra):
    base = {"id": "catedral-santiago", "rdf": "CATEDRAL SANTIAGO", "categoria": "iglesia",
            "titulo": {"es": "Catedral de Santiago", "eu": "Santiago Katedrala"}, "direccion": "Plazuela de Santiago, 1"}
    return {**base, **extra}


class ImprescindiblesTest(unittest.TestCase):
    def setUp(self):
        self.rdf = FIXTURE.read_bytes()

    def test_ed50_with_swapped_axes(self):
        # Valores del RDF: «northing» trae la X y «easting», la Y. Referencia: el informe de la fuente.
        lat, lon = imp.ed50_utm_to_wgs84(505438.49, 4790850.17)
        self.assertLess(imp.haversine_m((lat, lon), (43.26856, -2.93425)), 2)
        # Y queda a unos 20 m del Guggenheim de lugares.json (OSM).
        self.assertLess(imp.haversine_m((lat, lon), (43.26843, -2.93406)), 30)

    def test_parse_rdf_trims_names(self):
        places = imp.parse_rdf(self.rdf)
        self.assertEqual(set(places), {"MUSEO GUGGENHEIM BILBAO", "CATEDRAL SANTIAGO", "SEDE DE EDP"})

    def test_build_uses_lugares_json_when_known(self):
        selection = {"imprescindibles": [
            entry(),
            entry(id="guggenheim", rdf="MUSEO GUGGENHEIM BILBAO", categoria="museo", lugar="guggenheim",
                  titulo={"es": "Museo Guggenheim Bilbao", "eu": "Guggenheim Bilbao Museoa"}, direccion="Avenida Abandoibarra, 2"),
        ]}
        data, summary = imp.build(self.rdf, selection, PLACES, NOW)
        cathedral, museum = data["planes"]
        self.assertEqual(cathedral["tipo"], "imprescindible")
        self.assertEqual(cathedral["coords_origen"], "rdf-ed50")
        self.assertLess(imp.haversine_m(tuple(cathedral["coords"]), (43.25742, -2.92392)), 5)
        self.assertEqual(museum["coords"], [43.26843, -2.93406])
        self.assertEqual(museum["coords_origen"], "lugares.json:guggenheim")
        self.assertEqual(museum["licencia"], "CC BY 3.0 ES")
        self.assertEqual(data["generado"], "2026-12-13T12:00:00+01:00")
        self.assertIn("2 imprescindibles", summary[0])

    def test_build_rejects_bad_selection(self):
        cases = {
            "no está en el RDF": [entry(rdf="CATEDRAL DE NINGUNA PARTE")],
            "categoría desconocida": [entry(categoria="bar")],
            "Id repetido": [entry(), entry()],
            "no está en lugares.json": [entry(lugar="no-existe")],
            "falta el nombre": [entry(titulo={"es": "Catedral de Santiago", "eu": ""})],
        }
        for message, items in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(imp.ImportError_, message):
                    imp.build(self.rdf, {"imprescindibles": items}, PLACES, NOW)

    def test_curated_selection_matches_published_file(self):
        # data/imprescindibles.json (curado) y site/planes/imprescindibles.json (publicado) cuadran.
        selection = json.loads((ROOT / "data" / "imprescindibles.json").read_text(encoding="utf-8"))["imprescindibles"]
        published = json.loads((ROOT / "site" / "planes" / "imprescindibles.json").read_text(encoding="utf-8"))["planes"]
        places = {p["id"] for p in json.loads((ROOT / "data" / "lugares.json").read_text(encoding="utf-8"))["lugares"]}
        self.assertEqual([e["id"] for e in selection], [p["id"] for p in published])
        for item, plan in zip(selection, published):
            with self.subTest(id=item["id"]):
                self.assertIn(item["categoria"], imp.CATEGORIES)
                self.assertEqual(item["titulo"], plan["titulo"])
                self.assertEqual(item["direccion"], plan["direccion"])
                self.assertTrue(imp.in_box(tuple(plan["coords"])))
                if item.get("lugar"):
                    self.assertIn(item["lugar"], places)
                    self.assertEqual(plan["coords_origen"], f"lugares.json:{item['lugar']}")
                else:
                    self.assertEqual(plan["coords_origen"], "rdf-ed50")
                # «ficha»: solo si existe planes/fichas/<id>.json con el mismo QID.
                if plan.get("ficha"):
                    ficha = json.loads((imp.FICHAS / f"{plan['id']}.json").read_text(encoding="utf-8"))
                    self.assertEqual(ficha["qid"], item.get("qid"))
                    if ficha["foto"]:
                        self.assertTrue((ROOT / "site" / ficha["foto"]["src"]).is_file())

    def test_main_writes_nothing_on_error(self):
        out = Path(self._tmp()) / "imprescindibles.json"
        code = imp.main(["--rdf", str(FIXTURE), "--out", str(out)])  # la selección real pide 40 lugares
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())

    def _tmp(self):
        import tempfile
        directory = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(directory, ignore_errors=True))
        return directory


if __name__ == "__main__":
    unittest.main()
