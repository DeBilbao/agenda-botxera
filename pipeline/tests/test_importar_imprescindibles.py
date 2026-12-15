"""Importación de los Imprescindibles (pipeline/tools/importar_imprescindibles.py)."""

import json
import sys
import tempfile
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


def PHOTO(pid):
    return {"src": f"planes/fotos/{pid}-0123abcd.jpg", "ancho": 1280, "alto": 960, "autor": "Agenda Botxera",
            "licencia": "CC BY 4.0"}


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
        self.assertIn("2 lugares (2 de 3 del RDF, 0 propios)", summary[0])

    def test_build_rejects_bad_selection(self):
        cases = {
            "no está en el RDF": [entry(rdf="CATEDRAL DE NINGUNA PARTE")],
            "categoría desconocida": [entry(categoria="discoteca")],
            "Id repetido": [entry(), entry()],
            "no está en lugares.json": [entry(lugar="no-existe")],
            "falta el nombre": [entry(titulo={"es": "Catedral de Santiago", "eu": ""})],
        }
        for message, items in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(imp.ImportError_, message):
                    imp.build(self.rdf, {"imprescindibles": items}, PLACES, NOW)

    def test_own_places_without_rdf(self):
        own = {"id": "bar-mugi", "categoria": "bar", "titulo": {"es": "Mugi", "eu": {"texto": "Mugi", "_revisar": True}},
               "direccion": "Licenciado Poza kalea, 55", "coords": [43.262236, -2.942679], "coords_origen": "osm:node/123",
               "osm": "node/123", "osm_distancia_m": 12, "web": "https://mugi.example", "horario": "Mo-Su 09:00-23:00",
               "nota": "Pintxos de siempre.", "fuente_incidencia": 7}
        data, summary = imp.build(self.rdf, {"imprescindibles": [entry(nota="Gótico."), own]}, PLACES, NOW)
        cathedral, bar = data["planes"]
        self.assertEqual(cathedral["nota"], {"es": "Gótico."})
        self.assertEqual(bar["tipo"], "comer")
        self.assertEqual(bar["titulo"], {"es": "Mugi", "eu": "Mugi"})  # el _revisar no llega a la web
        self.assertEqual(bar["fuente"], "Selección de Agenda Botxera")
        self.assertNotIn("licencia", bar)
        for key, value in (("osm", "node/123"), ("web", "https://mugi.example"), ("horario", "Mo-Su 09:00-23:00"),
                           ("nota", {"es": "Pintxos de siempre."}), ("coords_origen", "osm:node/123")):
            self.assertEqual(bar[key], value, key)
        self.assertIn("1 propios", summary[0])
        # Sin entradas del RDF, no hace falta el RDF.
        data, _ = imp.build(None, {"imprescindibles": [own]}, PLACES, NOW)
        self.assertEqual(data["planes"][0]["id"], "bar-mugi")

    def test_more_fields_and_own_photos(self):
        own = {"id": "mugi", "categoria": "restaurante", "titulo": {"es": "Mugi", "eu": "Mugi"},
               "direccion": "Licenciado Poza kalea, 55", "direccion_origen": "osm-portal-cercano",
               "coords": [43.26, -2.94], "coords_origen": "usuario:enlace-mapa", "telefono": "+34 944 150 500",
               "cocina": ["pintxos", "basque"], "terraza": True, "accesible": "parcial", "fotos_propias": [PHOTO("mugi")]}
        data, _ = imp.build(self.rdf, {"imprescindibles": [entry(web="https://catedral.example/",
                                                                 fotos_propias=[PHOTO("catedral-santiago")]), own]},
                            PLACES, NOW)
        cathedral, bar = data["planes"]
        self.assertEqual(cathedral["web"], "https://catedral.example/")
        self.assertEqual(cathedral["licencia"], "CC BY 3.0 ES")  # la de los datos; la de la foto va en la foto
        self.assertEqual(cathedral["fotos_propias"][0]["licencia"], "CC BY 4.0")
        for key, value in (("telefono", "+34 944 150 500"), ("cocina", ["pintxos", "basque"]), ("terraza", True),
                           ("accesible", "parcial")):
            self.assertEqual(bar[key], value, key)
        self.assertEqual(bar["direccion_origen"], "osm-portal-cercano")
        self.assertEqual(bar["fotos_propias"], [{**PHOTO("mugi"), "licencia_url": "https://creativecommons.org/licenses/by/4.0/deed.es"}])
        self.assertEqual(imp.own_photo_files(data), {"catedral-santiago-0123abcd.jpg", "mugi-0123abcd.jpg"})

    def test_wikimedia_never_deletes_own_photos(self):
        with tempfile.TemporaryDirectory() as tmp:
            fichas, fotos = Path(tmp) / "fichas", Path(tmp) / "fotos"
            fotos.mkdir()
            for name in ("mugi-0123abcd.jpg", "mugi-99999999.jpg", "viejo.jpg"):
                (fotos / name).write_bytes(b"x")
            imp.write_wikimedia({}, {}, fichas, fotos, keep={"mugi-0123abcd.jpg"})
            self.assertEqual(sorted(p.name for p in fotos.iterdir()), ["mugi-0123abcd.jpg"])
            (fotos / "mugi-99999999.jpg").write_bytes(b"x")
            imp.write_wikimedia({}, {}, fichas, fotos, only={"mugi"}, keep={"mugi-0123abcd.jpg"})
            self.assertEqual(sorted(p.name for p in fotos.iterdir()), ["mugi-0123abcd.jpg"])

    def test_own_places_are_validated(self):
        own = {"id": "x", "categoria": "copas", "titulo": {"es": "X", "eu": "X"}, "direccion": "Calle, 1",
               "coords": [43.26, -2.93], "coords_origen": "usuario:enlace-mapa"}
        cases = {
            "hacen falta «coords»": {**own, "coords": None},
            "coords_origen": {**own, "coords_origen": "google"},
            "fuera de Bilbao": {**own, "coords": [40.4, -3.7]},
            "web debe ser https": {**own, "web": "http://x.example"},
            "pasa de 400": {**own, "nota": "x" * 401},
            "sin la de castellano": {**own, "nota_eu": "Bai"},
            "hace falta el RDF": entry(),
            "teléfono mal escrito": {**own, "telefono": "944 15 05 00"},
            "cocina desconocida": {**own, "cocina": ["thai"]},
            "si o parcial": {**own, "accesible": "yes"},
            "direccion_origen": {**own, "direccion_origen": "google"},
            "foto propia mal descrita": {**own, "fotos_propias": [{"src": "planes/fotos/otro-0123abcd.jpg", "ancho": 10,
                                                                     "alto": 10, "autor": "Agenda Botxera",
                                                                     "licencia": "CC BY 4.0"}]},
            "como mucho": {**own, "fotos_propias": [PHOTO("x")] * 4},
        }
        for message, item in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(imp.ImportError_, message):
                    imp.build(None, {"imprescindibles": [item]}, PLACES, NOW)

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
