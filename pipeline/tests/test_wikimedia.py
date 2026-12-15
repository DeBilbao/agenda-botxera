"""Fichas ampliadas de los Imprescindibles: Wikidata, Wikipedia y Commons (pipeline/tools/wikimedia.py).

Ningún test hace peticiones de red: FakeClient responde con las fixtures de fixtures/wikimedia/.
"""

import io
import json
import shutil
import struct
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import importar_imprescindibles as imp  # noqa: E402
import wikimedia as wm  # noqa: E402

FIX = ROOT / "pipeline" / "tests" / "fixtures" / "wikimedia"
RDF = ROOT / "pipeline" / "tests" / "fixtures" / "imprescindibles" / "lugares_interes_turistico.rdf"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def tiny_jpeg(width=960, height=640) -> bytes:
    """Cabecera JPEG mínima: SOI, APP0 y SOF0 con las medidas."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


class FakeClient:
    def __init__(self, fail_on=None):
        self.entities_data = load("entities.json")["entities"]
        self.labels_data = load("labels.json")["entities"]
        self.summaries = load("summaries.json")["summaries"]
        self.pages = {p["title"]: p for p in load("commons.json")["query"]["pages"]}
        self.fail_on = fail_on
        self.files_asked = []

    def _maybe_fail(self, what):
        if self.fail_on == what:
            raise wm.WikimediaError(f"fallo simulado en {what}")

    def entities(self, ids, props, languages="es|eu"):
        self._maybe_fail("entities")
        source = self.labels_data if props == "labels" else self.entities_data
        return {i: source.get(i, {"id": i, "missing": ""}) for i in ids}

    def summary(self, lang, title):
        self._maybe_fail("summary")
        return self.summaries.get(f"{lang}|{title}")

    def imageinfo(self, files):
        self._maybe_fail("imageinfo")
        self.files_asked += files
        return {f: self.pages.get(f"File:{f}", {"missing": True}) for f in files}

    def get(self, url, missing_ok=False):
        self._maybe_fail("get")
        return tiny_jpeg()


PLACES = [
    {"id": "catedral-santiago", "qid": "Q2350964", "coords": [43.25695, -2.92335]},
    {"id": "arkeologi-museoa", "qid": "Q16335759", "coords": [43.25887, -2.92144]},
    {"id": "guggenheim", "qid": "Q179199", "coords": [43.26843, -2.93406]},
    {"id": "bizkaia-aretoa", "qid": None, "coords": [43.2672, -2.9395]},
]


class ParseTest(unittest.TestCase):
    def test_parse_entity(self):
        ents = load("entities.json")["entities"]
        cathedral = wm.parse_entity(ents["Q2350964"])
        self.assertEqual(cathedral["articulos"], {"es": "Catedral de Santiago (Bilbao)", "eu": "Bilboko Done Jakue katedrala"})
        self.assertEqual(cathedral["p18"], "Iglesia Catedral de Santiago.jpg")
        self.assertAlmostEqual(cathedral["coords"][0], 43.256944)
        self.assertTrue(cathedral["web"].startswith("http"))
        self.assertIsNone(cathedral["anio"])  # «+1400» con precisión de siglo: sin año
        museum = wm.parse_entity(ents["Q16335759"])
        self.assertEqual(list(museum["articulos"]), ["eu"])
        self.assertIsNone(museum["p18"])
        gugg = wm.parse_entity(ents["Q179199"])
        self.assertEqual(gugg["anio"], 1997)
        self.assertEqual(gugg["arquitectos"], ["Q180374"])
        with self.assertRaises(ValueError):
            wm.parse_entity({"id": "Q1", "missing": ""})

    def test_year_precisions_and_ranks(self):
        self.assertEqual(wm.year_of({"time": "+1908-00-00T00:00:00Z", "precision": 9}), 1908)
        self.assertEqual(wm.year_of({"time": "+1997-10-18T00:00:00Z", "precision": 11}), 1997)
        self.assertIsNone(wm.year_of({"time": "+1900-00-00T00:00:00Z", "precision": 8}))
        self.assertIsNone(wm.year_of({"time": "-0050-00-00T00:00:00Z", "precision": 9}))
        claim = lambda value, rank: {"mainsnak": {"snaktype": "value", "datavalue": {"value": value}}, "rank": rank}  # noqa: E731
        claims = {"P18": [claim("vieja.jpg", "deprecated"), claim("normal.jpg", "normal"), claim("buena.jpg", "preferred")]}
        self.assertEqual(wm.best_value(claims, "P18"), "buena.jpg")
        self.assertEqual(wm.best_value({"P18": [claim("vieja.jpg", "deprecated")]}, "P18"), None)

    def test_labels_of(self):
        self.assertEqual(wm.labels_of(load("labels.json")["entities"]["Q180374"]), {"es": "Frank Gehry", "eu": "Frank Gehry"})
        self.assertEqual(wm.labels_of({"labels": {"mul": {"value": "Ana"}}}), {"es": "Ana", "eu": "Ana"})
        self.assertIsNone(wm.labels_of({"labels": {}}))


class CommonsTest(unittest.TestCase):
    def test_clean_artist(self):
        html = ('<a rel="nofollow" class="external text" href="https://www.flickr.com/x">Naotake Murayama</a>\xa0'
                '<span class="mw-valign-text-top noprint"><a href="#"><img alt="Edit" src="x.png"></a></span>')
        self.assertEqual(wm.clean_artist(html), "Naotake Murayama")
        self.assertEqual(wm.clean_artist("Zarateman &amp; otros"), "Zarateman & otros")
        self.assertEqual(wm.clean_artist(""), "")
        self.assertEqual(wm.clean_artist(None), "")
        self.assertEqual(wm.clean_artist('<span class="noprint"><span>a</span></span> Ebaki'), "Ebaki")

    def test_licenses(self):
        for name in ("CC BY 2.0", "CC BY-SA 3.0 es", "CC BY-SA 4.0", "CC BY 3.0 de-at", "CC0", "CC0 1.0", "Public domain"):
            with self.subTest(name=name):
                self.assertTrue(wm.license_ok(name))
        for name in ("GFDL", "CC BY-NC 2.0", "CC BY-ND 4.0", "All rights reserved", "", None, "Copyrighted free use"):
            with self.subTest(name=name):
                self.assertFalse(wm.license_ok(name))

    def test_photo_from_imageinfo(self):
        page = load("commons.json")["query"]["pages"][0]
        photo, warning = wm.photo_from_imageinfo(page)
        self.assertIsNone(warning)
        self.assertEqual((photo["autor"], photo["licencia"]), ("Patxi952", "CC BY-SA 3.0 es"))
        self.assertEqual(photo["licencia_url"], "https://creativecommons.org/licenses/by-sa/3.0/es/")
        self.assertNotIn("?", photo["thumb"])
        no_author = json.loads(json.dumps(page))
        no_author["imageinfo"][0]["extmetadata"]["Artist"]["value"] = ""
        self.assertEqual(wm.photo_from_imageinfo(no_author), (None, "Commons no da el autor"))
        gfdl = json.loads(json.dumps(page))
        gfdl["imageinfo"][0]["extmetadata"]["LicenseShortName"]["value"] = "GFDL"
        self.assertIn("no aceptada", wm.photo_from_imageinfo(gfdl)[1])
        self.assertEqual(wm.photo_from_imageinfo({"missing": True})[0], None)

    def test_image_size(self):
        self.assertEqual(wm.image_size(tiny_jpeg(960, 1445)), (960, 1445, "jpg"))
        png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 960, 500) + b"\x08\x02\x00\x00\x00"
        self.assertEqual(wm.image_size(png), (960, 500, "png"))
        with self.assertRaises(ValueError):
            wm.image_size(b"GIF89a")


class TextTest(unittest.TestCase):
    def test_trim_extract(self):
        self.assertEqual(wm.trim_extract("Corto. Y ya."), ("Corto. Y ya.", False))
        long = "Primera frase bastante larga. " * 40
        text, cut = wm.trim_extract(long)
        self.assertTrue(cut)
        self.assertLessEqual(len(text), wm.EXTRACT_MAX)
        self.assertTrue(text.endswith("larga."))
        self.assertEqual(wm.trim_extract("a" * 1000), ("", True))

    def test_summary_must_match_qid(self):
        summary = load("summaries.json")["summaries"]["es|Catedral de Santiago (Bilbao)"]
        text, warning = wm.text_from_summary(summary, "Q2350964")
        self.assertIsNone(warning)
        self.assertEqual(text["url"], "https://es.wikipedia.org/wiki/Catedral_de_Santiago_(Bilbao)")
        self.assertFalse(text["recortado"])
        self.assertEqual(wm.text_from_summary(summary, "Q1")[0], None)
        self.assertEqual(wm.text_from_summary({**summary, "type": "disambiguation"}, "Q2350964")[0], None)


class CollectTest(unittest.TestCase):
    def test_collect(self):
        fichas, photos, lines = wm.collect(PLACES, FakeClient(), "2026-12-14")
        self.assertEqual(sorted(fichas), ["arkeologi-museoa", "catedral-santiago", "guggenheim"])
        cathedral = fichas["catedral-santiago"]
        self.assertEqual(sorted(cathedral["texto"]), ["es", "eu"])
        self.assertRegex(cathedral["foto"]["src"], r"^planes/fotos/catedral-santiago-[0-9a-f]{8}\.jpg$")
        self.assertEqual((cathedral["foto"]["ancho"], cathedral["foto"]["alto"]), (960, 640))
        self.assertIsNone(cathedral["anio"])
        self.assertEqual(cathedral["wikidata_url"], "https://www.wikidata.org/wiki/Q2350964")
        museum = fichas["arkeologi-museoa"]
        self.assertEqual(list(museum["texto"]), ["eu"])  # sin artículo en castellano
        self.assertIsNone(museum["foto"])                 # sin P18
        gugg = fichas["guggenheim"]
        self.assertEqual(list(gugg["texto"]), ["es"])     # el de euskera da 404 en la fixture
        self.assertEqual(gugg["arquitectos"], [{"es": "Frank Gehry", "eu": "Frank Gehry"}])
        self.assertEqual(gugg["anio"], 1997)
        self.assertEqual(sorted(photos), ["catedral-santiago", "guggenheim"])
        self.assertTrue(any("guggenheim" in line and "eu: el artículo no existe" in line for line in lines))

    def test_far_p625_drops_the_place(self):
        places = [{**PLACES[0], "coords": [43.2630, -2.9350]}]  # a más de 300 m de la catedral
        fichas, photos, lines = wm.collect(places, FakeClient(), "2026-12-14")
        self.assertEqual((fichas, photos), ({}, {}))
        self.assertIn("✖ catedral-santiago", lines[0])

    def test_photo_override_and_none(self):
        client = FakeClient()
        places = [{**PLACES[0], "foto": False}, {**PLACES[2], "foto": "001 Bilbao - Museo de Pasos de Semana Santa.jpg"}]
        fichas, photos, _ = wm.collect(places, client, "2026-12-14")
        self.assertIsNone(fichas["catedral-santiago"]["foto"])
        self.assertEqual(client.files_asked, ["001 Bilbao - Museo de Pasos de Semana Santa.jpg"])
        self.assertEqual(fichas["guggenheim"]["foto"]["autor"], "Ebaki")
        self.assertEqual(sorted(photos), ["guggenheim"])

    def test_client_retries_maxlag_and_404(self):
        calls = []

        def opener(request):
            calls.append(request.full_url)
            if "summary" in request.full_url:
                raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b""))
            if len(calls) == 1:
                return b'{"error": {"code": "maxlag", "info": "lag"}}'
            return b'{"entities": {"Q1": {"id": "Q1"}}}'

        sleeps = []
        client = wm.Client(opener=opener, sleep=sleeps.append)
        self.assertEqual(client.entities(["Q1"], "labels"), {"Q1": {"id": "Q1"}})
        self.assertIn("maxlag=5", calls[0])
        self.assertIsNone(client.summary("eu", "Ez dago"))
        self.assertIn(wm.PAUSE_S, sleeps)

    def test_client_sends_project_user_agent(self):
        seen = []

        def opener(request):
            seen.append(request.get_header("User-agent"))
            return b"{}"

        wm.Client(opener=opener, sleep=lambda s: None).api(wm.WIKIDATA_API, {"action": "wbgetentities"})
        self.assertEqual(seen, [wm.USER_AGENT])
        self.assertNotIn("@", wm.USER_AGENT)


class ImportWithWikimediaTest(unittest.TestCase):
    SELECTION = {"_comentario": "", "imprescindibles": [
        {"id": "catedral-santiago", "rdf": "CATEDRAL SANTIAGO", "titulo": {"es": "Catedral de Santiago", "eu": "Santiago Katedrala"},
         "categoria": "iglesia", "direccion": "Plazuela de Santiago, 1", "qid": "Q2350964"},
        {"id": "guggenheim", "rdf": "MUSEO GUGGENHEIM BILBAO", "titulo": {"es": "Museo Guggenheim Bilbao", "eu": "Guggenheim Bilbao Museoa"},
         "categoria": "museo", "direccion": "Avenida Abandoibarra, 2", "lugar": "guggenheim", "qid": "Q179199", "foto": False},
        {"id": "sede-edp", "rdf": "SEDE DE EDP", "titulo": {"es": "Sede de EDP", "eu": "EDPren egoitza"},
         "categoria": "arquitectura", "direccion": "Calle Lehendakari Leizaola"},
    ]}

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "sel.json").write_text(json.dumps(self.SELECTION), encoding="utf-8")
        (self.dir / "lugares.json").write_text(json.dumps({"lugares": [{"id": "guggenheim", "coords": [43.26843, -2.93406]}]}), encoding="utf-8")
        self.out, self.fichas, self.fotos = self.dir / "site" / "imp.json", self.dir / "site" / "fichas", self.dir / "site" / "fotos"
        for target, value in (("SELECTION", self.dir / "sel.json"), ("PLACES", self.dir / "lugares.json")):
            patcher = mock.patch.object(imp, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, client, *extra):
        args = ["--rdf", str(RDF), "--out", str(self.out), "--fichas", str(self.fichas), "--fotos", str(self.fotos), *extra]
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            return imp.main(args, client=client)

    def test_writes_fichas_photos_and_flags(self):
        self.fotos.mkdir(parents=True)
        (self.fotos / "vieja.jpg").write_bytes(b"x")
        self.assertEqual(self.run_main(FakeClient(), "--wikimedia"), 0)
        index = {p["id"]: p for p in json.loads(self.out.read_text(encoding="utf-8"))["planes"]}
        self.assertTrue(index["catedral-santiago"]["ficha"])
        self.assertTrue(index["guggenheim"]["ficha"])
        self.assertNotIn("ficha", index["sede-edp"])
        self.assertEqual(sorted(p.name for p in self.fichas.iterdir()), ["catedral-santiago.json", "guggenheim.json"])
        # La vieja se borra; guggenheim, sin foto. El nombre lleva un hash corto del contenido.
        self.assertRegex(" ".join(p.name for p in self.fotos.iterdir()), r"^catedral-santiago-[0-9a-f]{8}\.jpg$")
        ficha = json.loads((self.fichas / "guggenheim.json").read_text(encoding="utf-8"))
        self.assertIsNone(ficha["foto"])
        # Sin --wikimedia se conserva la marca de las fichas que existen con el mismo QID.
        self.assertEqual(self.run_main(None), 0)
        index = {p["id"]: p for p in json.loads(self.out.read_text(encoding="utf-8"))["planes"]}
        self.assertTrue(index["catedral-santiago"]["ficha"])

    def test_solo_touches_only_those_places(self):
        self.assertEqual(self.run_main(FakeClient(), "--wikimedia"), 0)
        guggenheim = (self.fichas / "guggenheim.json").read_text(encoding="utf-8")
        (self.fotos / "otro-lugar.jpg").write_bytes(b"x")          # de otro lugar: no se toca
        (self.fotos / "catedral-santiago-00000000.jpg").write_bytes(b"x")  # foto vieja de la catedral: se borra
        asked = []

        class Tracking(FakeClient):
            def entities(self, ids, props, languages="es|eu"):
                asked.extend(ids)
                return super().entities(ids, props, languages)

        self.assertEqual(self.run_main(Tracking(), "--wikimedia", "--solo", "catedral-santiago"), 0)
        names = sorted(p.name for p in self.fotos.iterdir())
        self.assertIn("otro-lugar.jpg", names)
        self.assertNotIn("catedral-santiago-00000000.jpg", names)
        self.assertEqual(len([n for n in names if n.startswith("catedral-santiago-")]), 1)
        self.assertEqual((self.fichas / "guggenheim.json").read_text(encoding="utf-8"), guggenheim)
        index = {p["id"]: p for p in json.loads(self.out.read_text(encoding="utf-8"))["planes"]}
        self.assertTrue(index["guggenheim"]["ficha"])  # ficha que ya estaba, marcada sin pedirla
        self.assertNotIn("Q179199", asked)  # a Wikidata solo se le pide la catedral

    def test_solo_needs_known_ids(self):
        self.assertEqual(self.run_main(FakeClient(), "--wikimedia", "--solo", "no-existe"), 1)
        self.assertFalse(self.out.exists())

    def test_all_or_nothing(self):
        for step in ("entities", "summary", "imageinfo", "get"):
            with self.subTest(step=step):
                self.assertEqual(self.run_main(FakeClient(fail_on=step), "--wikimedia"), 1)
                self.assertFalse(self.out.exists())
                self.assertFalse(self.fichas.exists())
                self.assertFalse(self.fotos.exists())


if __name__ == "__main__":
    unittest.main()
