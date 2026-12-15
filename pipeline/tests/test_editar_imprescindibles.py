"""Editor local de data/imprescindibles.json (pipeline/tools/editar_imprescindibles.py)."""

import http.client
import json
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import editar_imprescindibles as ed  # noqa: E402

sys.path.insert(0, str(ROOT / "pipeline" / "tests"))
from test_wikimedia import FakeClient  # noqa: E402

FIXTURE = ROOT / "pipeline" / "tests" / "fixtures" / "imprescindibles" / "lugares_interes_turistico.rdf"
PLACES = {"lugares": [{"id": "guggenheim", "nombre": "Museo Guggenheim Bilbao", "coords": [43.26843, -2.93406]}]}
CATHEDRAL = {"id": "catedral-santiago", "rdf": "CATEDRAL SANTIAGO", "categoria": "iglesia",
             "titulo": {"es": "Catedral de Santiago", "eu": "Santiago Katedrala"}, "direccion": "Plazuela de Santiago, 1",
             "osm": "relation/7560683", "osm_distancia_m": 29}


class CleanAndValidateTest(unittest.TestCase):
    def test_clean_entry_orders_keys_and_drops_empty(self):
        raw = {"direccion": " Calle Ribera, 24 ", "lugar": "", "osm": "", "osm_distancia_m": "",
               "titulo": {"eu": "San Anton eliza", "es": "Iglesia de San Antón"}, "categoria": "iglesia",
               "rdf": "IGLESIA SAN ANTÓN", "id": "san-anton"}
        entry = ed.clean_entry(raw)
        self.assertEqual(list(entry), ["id", "rdf", "titulo", "categoria", "direccion"])
        self.assertEqual(entry["direccion"], "Calle Ribera, 24")

    def test_clean_entry_tolerates_bad_osm_distance(self):
        entry = ed.clean_entry({**CATHEDRAL, "osm_distancia_m": "unos 30"})
        self.assertEqual(entry["osm"], "relation/7560683")
        self.assertNotIn("osm_distancia_m", entry)

    def test_validate(self):
        rdf = FIXTURE.read_bytes()
        entries, data, summary, errors = ed.validate([CATHEDRAL], rdf, PLACES)
        self.assertEqual(errors, [])
        self.assertEqual(data["planes"][0]["coords_origen"], "rdf-ed50")
        self.assertIn("1 lugares (1 de 3 del RDF", summary[0])
        for bad, message in (({**CATHEDRAL, "id": "Catedral Santiago"}, "minúsculas"),
                             ({**CATHEDRAL, "rdf": "NO EXISTE"}, "no está en el RDF")):
            with self.subTest(message=message):
                _, data, _, errors = ed.validate([bad], rdf, PLACES)
                self.assertIsNone(data)
                self.assertIn(message, errors[0])


class QidTest(unittest.TestCase):
    def test_clean_entry_keeps_qid_and_photo(self):
        entry = ed.clean_entry({**CATHEDRAL, "qid": " q2350964 ", "foto": False})
        self.assertEqual(entry["qid"], "Q2350964")
        self.assertIs(entry["foto"], False)
        self.assertEqual(list(entry)[-2:], ["qid", "foto"])
        self.assertEqual(ed.clean_entry({**CATHEDRAL, "foto": " Otra.jpg "})["foto"], "Otra.jpg")
        self.assertNotIn("foto", ed.clean_entry({**CATHEDRAL, "foto": ""}))

    def test_validate_rejects_bad_or_repeated_qid(self):
        rdf = FIXTURE.read_bytes()
        museum = {"id": "guggenheim", "rdf": "MUSEO GUGGENHEIM BILBAO", "categoria": "museo", "lugar": "guggenheim",
                  "titulo": {"es": "Museo Guggenheim Bilbao", "eu": "Guggenheim Bilbao Museoa"}, "direccion": "Avenida Abandoibarra, 2"}
        cases = {
            "mal escrito": [{**CATHEDRAL, "qid": "Q0123"}],
            "ya lo usa": [{**CATHEDRAL, "qid": "Q2350964"}, {**museum, "qid": "Q2350964"}],
        }
        for message, items in cases.items():
            with self.subTest(message=message):
                _, data, _, errors = ed.validate(items, rdf, PLACES)
                self.assertIsNone(data)
                self.assertIn(message, errors[0])
        _, data, _, errors = ed.validate([{**CATHEDRAL, "qid": "Q2350964"}, {**museum, "qid": "Q179199"}], rdf, PLACES)
        self.assertEqual(errors, [])


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.selection = self.dir / "imprescindibles.json"
        self.selection.write_text(json.dumps({"_comentario": "nota", "imprescindibles": [CATHEDRAL]}), encoding="utf-8")
        places = self.dir / "lugares.json"
        places.write_text(json.dumps(PLACES), encoding="utf-8")
        self.out = self.dir / "publicado.json"
        self.fichas, self.fotos = self.dir / "fichas", self.dir / "fotos"
        self.editor = ed.Editor(FIXTURE.read_bytes(), self.selection, places, self.out,
                                fichas_dir=self.fichas, fotos_dir=self.fotos, client_factory=FakeClient)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = ed.make_handler(self.editor, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, token=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        if token:
            headers["X-Token"] = token
        conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res.status, data

    def test_page_carries_token_and_data_lists_rdf(self):
        status, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(self.editor.token.encode(), page)
        status, data = self.request("GET", "/api/datos")
        data = json.loads(data)
        self.assertEqual([r["es"] for r in data["rdf"]], ["CATEDRAL SANTIAGO", "MUSEO GUGGENHEIM BILBAO", "SEDE DE EDP"])
        self.assertEqual(data["seleccion"][0]["id"], "catedral-santiago")

    def test_writes_need_token_and_local_host(self):
        body = {"seleccion": [CATHEDRAL]}
        self.assertEqual(self.request("POST", "/api/guardar", body)[0], 403)
        self.assertEqual(self.request("POST", "/api/guardar", body, token="otro")[0], 403)
        self.assertEqual(self.request("GET", "/", host="ataque.example:80")[0], 403)
        self.assertEqual(self.request("POST", "/api/guardar", body, token=self.editor.token, host=f"evil.example:{self.port}")[0], 403)

    def test_save_and_import(self):
        museum = {"id": "guggenheim", "rdf": "MUSEO GUGGENHEIM BILBAO", "categoria": "museo", "lugar": "guggenheim",
                  "titulo": {"es": "Museo Guggenheim Bilbao", "eu": "Guggenheim Bilbao Museoa"}, "direccion": "Avenida Abandoibarra, 2"}
        status, data = self.request("POST", "/api/guardar", {"seleccion": [museum, CATHEDRAL]}, token=self.editor.token)
        result = json.loads(data)
        self.assertTrue(result["ok"], result)
        saved = json.loads(self.selection.read_text(encoding="utf-8"))
        self.assertEqual(saved["_comentario"], "nota")
        self.assertEqual([e["id"] for e in saved["imprescindibles"]], ["guggenheim", "catedral-santiago"])
        self.assertFalse(self.out.exists())
        status, data = self.request("POST", "/api/importar", {"seleccion": [museum, CATHEDRAL]}, token=self.editor.token)
        self.assertTrue(json.loads(data)["ok"])
        published = json.loads(self.out.read_text(encoding="utf-8"))["planes"]
        self.assertEqual(published[0]["coords_origen"], "lugares.json:guggenheim")

    def test_import_with_wikimedia_shows_previews_and_photos(self):
        body = {"seleccion": [{**CATHEDRAL, "qid": "Q2350964"}], "wikimedia": True}
        status, data = self.request("POST", "/api/importar", body, token=self.editor.token)
        result = json.loads(data)
        self.assertTrue(result["ok"], result)
        preview = result["fichas"]["catedral-santiago"]
        self.assertRegex(preview["foto"]["src"], r"^/fotos/catedral-santiago-[0-9a-f]{8}\.jpg$")
        self.assertEqual(preview["foto"]["autor"], "Patxi952")
        self.assertEqual(sorted(preview["texto"]), ["es", "eu"])
        self.assertTrue(json.loads(self.out.read_text(encoding="utf-8"))["planes"][0]["ficha"])
        self.assertEqual(self.request("GET", preview["foto"]["src"])[0], 200)
        self.assertEqual(self.request("GET", preview["foto"]["src"] + "?t=1")[0], 200)
        for bad in ("/fotos/../imprescindibles.json", "/fotos/%2e%2e/x.jpg", "/fotos/nada.jpg"):
            self.assertEqual(self.request("GET", bad)[0], 404, bad)

    def test_wikimedia_failure_writes_nothing(self):
        self.editor.client_factory = lambda: FakeClient(fail_on="summary")
        before = self.selection.read_text(encoding="utf-8")
        body = {"seleccion": [{**CATHEDRAL, "qid": "Q2350964", "titulo": {"es": "Otro", "eu": "Beste"}}], "wikimedia": True}
        result = json.loads(self.request("POST", "/api/importar", body, token=self.editor.token)[1])
        self.assertFalse(result["ok"])
        self.assertIn("Wikimedia", result["errores"][0])
        self.assertEqual(self.selection.read_text(encoding="utf-8"), before)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.fichas.exists())

    def test_search_needs_token(self):
        class Searcher(FakeClient):
            def search(self, text, limit=5):
                return [{"qid": "Q2350964", "etiqueta": text}]
        self.editor.client_factory = Searcher
        self.assertEqual(self.request("POST", "/api/buscar", {"q": "Catedral"})[0], 403)
        result = json.loads(self.request("POST", "/api/buscar", {"q": "Catedral"}, token=self.editor.token)[1])
        self.assertEqual(result["candidatos"][0]["qid"], "Q2350964")

    def test_invalid_selection_writes_nothing(self):
        before = self.selection.read_text(encoding="utf-8")
        status, data = self.request("POST", "/api/guardar", {"seleccion": [{**CATHEDRAL, "categoria": "discoteca"}]}, token=self.editor.token)
        result = json.loads(data)
        self.assertFalse(result["ok"])
        self.assertIn("categoría desconocida", result["errores"][0])
        self.assertEqual(self.selection.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
