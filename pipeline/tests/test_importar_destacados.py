"""Destacados de «Planes» (pipeline/tools/importar_destacados.py, site/js/citas.js; SPECS §5.2, §12).

Ningún test hace peticiones de red. El orden de la lista (site/js/citas.js) se prueba con node si
está instalado; si no, se salta.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import fotos_propias  # noqa: E402
import importar_destacados as imp  # noqa: E402
import importar_imprescindibles as impr  # noqa: E402
import wikimedia as wm  # noqa: E402

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=ZoneInfo("Europe/Madrid"))
PLACES = {"lugares": [
    {"id": "arenal", "nombre": "El Arenal", "nombre_eu": "Areatza", "coords": [43.26079, -2.9234]},
    {"id": "sin-punto", "nombre": "Pendiente", "coords": None},
    {"id": "lejos", "nombre": "Fuera de Bilbao", "coords": [40.4, -3.7]},
]}
GPS_JPEG = ROOT / "pipeline" / "tests" / "fixtures" / "fotos" / "con-gps.jpg"


def four(es, eu, en, fr):
    return {"es": es, "eu": eu, "en": en, "fr": fr}


def cita(**extra):
    base = {
        "id": "santo-tomas",
        "nombre": four("Feria de Santo Tomás", "San Tomas azoka", "Saint Thomas Fair", "Foire de la Saint-Thomas"),
        "cuando": [{"desde": "12-21", "hasta": "12-21"}],
        "titulos": ["Santo Tomás"],
        "cuando_texto": four("21 de diciembre", "Abenduaren 21ean", "21 December", "Le 21 décembre"),
        "apartados": [{"clave": "cuando_donde", "texto": four("En El Arenal.", "Areatzan.", "In El Arenal.", "À El Arenal.")}],
        "enlaces": [{"texto": four("Web oficial", "Webgune ofiziala", "Official website", "Site officiel"),
                     "url": "https://www.bilbokokonpartsak.eus/?lang=es"}],
        "revisar": ["eu", "en", "fr"],
    }
    base.update(extra)
    return {k: v for k, v in base.items() if v is not ...}


def raw(*citas):
    return json.dumps({"citas": list(citas)}, ensure_ascii=False)


class BuildTest(unittest.TestCase):
    def test_plan_fields_prefix_and_coords_from_lugares(self):
        data, summary = imp.build(raw(cita(lugar="arenal"), cita(id="reyes", cuando=[{"desde": "01-05", "hasta": "01-05"}])),
                                  PLACES, NOW)
        tomas, reyes = data["planes"]
        self.assertEqual(tomas["id"], "cita-santo-tomas")
        self.assertEqual(tomas["cita"], "santo-tomas")
        self.assertEqual(tomas["tipo"], "destacado")
        self.assertEqual(tomas["titulo"], four("Feria de Santo Tomás", "San Tomas azoka", "Saint Thomas Fair", "Foire de la Saint-Thomas"))
        self.assertEqual(tomas["apartados"][0]["clave"], "cuando_donde")
        self.assertEqual(tomas["enlaces"][0]["url"], "https://www.bilbokokonpartsak.eus/?lang=es")
        self.assertNotIn("revisar", tomas)
        self.assertNotIn("web", tomas)
        self.assertEqual(tomas["coords"], [43.26079, -2.9234])
        self.assertEqual(tomas["coords_origen"], "lugares.json:arenal")
        self.assertEqual(tomas["lugar_nombre"], {"es": "El Arenal", "eu": "Areatza"})
        self.assertEqual(tomas["cuando"], [{"desde": "12-21", "hasta": "12-21"}])
        # Sin lugar, sin pin: nunca otras coordenadas (ni las del municipio).
        self.assertIsNone(reyes["coords"])
        self.assertNotIn("lugar_nombre", reyes)
        self.assertNotIn("titulos", tomas)
        self.assertEqual(data["generado"], "2026-12-21T12:00:00+01:00")
        self.assertIn("1 con lugar, 1 sin lugar", summary[0])

    def test_missing_es_is_an_error(self):
        texts = four("  ", "Zerbait", "Something", "Quelque chose")
        # El nombre lo valida antes «Destacado hoy» (featured.py), con es y eu obligatorios.
        with self.assertRaisesRegex(imp.ImportError_, "«nombre» debe ser"):
            imp.build(raw(cita(nombre=texts)), PLACES, NOW)
        cases = {
            "cuando_texto": cita(cuando_texto=texts),
            "apartado": cita(apartados=[{"clave": "acceso", "texto": {"eu": "Doan."}}]),
            "enlace": cita(enlaces=[{"texto": {"en": "Website"}, "url": "https://zinebi.eus/"}]),
        }
        for where, item in cases.items():
            with self.subTest(where=where), self.assertRaisesRegex(imp.ImportError_, f"{where}.*falta el texto en es"):
                imp.build(raw(item), PLACES, NOW)
        with self.assertRaisesRegex(imp.ImportError_, "cuando_texto: falta el texto"):
            imp.build(raw(cita(cuando_texto=...)), PLACES, NOW)
        with self.assertRaisesRegex(imp.ImportError_, "«apartados»"):
            imp.build(raw(cita(apartados=[])), PLACES, NOW)

    def test_missing_other_language_is_a_warning(self):
        data, summary = imp.build(raw(cita(apartados=[{"clave": "acceso", "texto": {"es": "Gratis.", "eu": "Doan."}}])), PLACES, NOW)
        self.assertEqual(data["planes"][0]["apartados"][0]["texto"], {"es": "Gratis.", "eu": "Doan."})
        warnings = [line for line in summary if "⚠" in line]
        self.assertEqual(len(warnings), 2, summary)
        self.assertTrue(any("falta en" in w for w in warnings) and any("falta fr" in w for w in warnings))

    def test_unknown_section_key(self):
        with self.assertRaisesRegex(imp.ImportError_, "clave de apartado desconocida «horario»"):
            imp.build(raw(cita(apartados=[{"clave": "horario", "texto": four("a", "b", "c", "d")}])), PLACES, NOW)

    def test_links_only_https(self):
        for url in ("http://zinebi.eus/", "zinebi.eus", "https://", "https://zinebi .eus/", 3):
            link = {"texto": four("Web oficial", "Webgune ofiziala", "Official website", "Site officiel"), "url": url}
            with self.subTest(url=url), self.assertRaisesRegex(imp.ImportError_, "debe ser https"):
                imp.build(raw(cita(enlaces=[link])), PLACES, NOW)
        data, _ = imp.build(raw(cita(enlaces=[])), PLACES, NOW)
        self.assertEqual(data["planes"][0]["enlaces"], [])
        with self.assertRaisesRegex(imp.ImportError_, "ya no se usan"):
            imp.build(raw(cita(web="https://zinebi.eus/")), PLACES, NOW)

    def test_duplicate_ids(self):
        with self.assertRaisesRegex(imp.ImportError_, "cita repetida: «santo-tomas»"):
            imp.build(raw(cita(), cita()), PLACES, NOW)

    def test_texts_must_not_expire(self):
        for text, what in (("La edición de 2026 trae 200 casetas.", "año"), ("Entrada: 5 €.", "precio"),
                           ("Quitado: el cartel.", "Quitado")):
            with self.subTest(text=text), self.assertRaisesRegex(imp.ImportError_, what):
                imp.build(raw(cita(apartados=[{"clave": "acceso", "texto": four(text, "a", "b", "c")}])), PLACES, NOW)

    def test_intro(self):
        intro = {"titulo": four("Cómo elegir", "Nola aukeratu", "How to choose", "Comment choisir"),
                 "puntos": [{"etiqueta": four("Con niños", "Haurrekin", "With children", "Avec des enfants"),
                             "texto": four("Kalealdia.", "Kalealdia.", "Kalealdia.", "Kalealdia.")}],
                 "revisar": ["eu", "en", "fr"]}
        data, _ = imp.build(json.dumps({"intro": intro, "citas": [cita()]}), PLACES, NOW)
        self.assertEqual(data["intro"], {k: v for k, v in intro.items() if k != "revisar"})
        self.assertEqual(list(data), ["generado", "intro", "planes"])
        with self.assertRaisesRegex(imp.ImportError_, "intro"):
            imp.build(json.dumps({"intro": {"titulo": intro["titulo"], "puntos": []}, "citas": [cita()]}), PLACES, NOW)

    def test_unknown_place_or_without_coords(self):
        for lugar in ("no-existe", "sin-punto"):
            with self.subTest(lugar=lugar), self.assertRaisesRegex(imp.ImportError_, "no está en lugares.json"):
                imp.build(raw(cita(lugar=lugar)), PLACES, NOW)
        with self.assertRaisesRegex(imp.ImportError_, "fuera de Bilbao"):
            imp.build(raw(cita(lugar="lejos")), PLACES, NOW)

    def test_bad_qid_and_photo(self):
        for qid in ("q123", "Q0", "Q12a", "https://www.wikidata.org/wiki/Q1"):
            with self.subTest(qid=qid), self.assertRaisesRegex(imp.ImportError_, "QID de Wikidata mal escrito"):
                imp.build(raw(cita(qid=qid)), PLACES, NOW)
        with self.assertRaisesRegex(imp.ImportError_, "ya lo usa"):
            imp.build(raw(cita(qid="Q1"), cita(id="reyes", qid="Q1")), PLACES, NOW)
        with self.assertRaisesRegex(imp.ImportError_, "«foto» va con «qid»"):
            imp.build(raw(cita(foto="x.jpg")), PLACES, NOW)
        data, _ = imp.build(raw(cita(qid="Q5858852", foto=False)), PLACES, NOW)
        self.assertNotIn("qid", data["planes"][0])

    def test_ids_do_not_clash(self):
        for taken in ({"cita-santo-tomas"}, {"cita-otra"}):
            with self.subTest(taken=taken), self.assertRaisesRegex(imp.ImportError_, "prefijo"):
                imp.build(raw(cita()), PLACES, NOW, taken=taken)
        data, _ = imp.build(raw(cita()), PLACES, NOW, taken={"santo-tomas", "guggenheim"})
        self.assertEqual(data["planes"][0]["id"], "cita-santo-tomas")
        # Los Imprescindibles no pueden usar el prefijo de las citas.
        selection = {"imprescindibles": [{"id": "cita-guggenheim", "categoria": "museo",
                                          "titulo": {"es": "A", "eu": "B"}, "direccion": "C",
                                          "coords": [43.26843, -2.93406], "coords_origen": "usuario:enlace-mapa"}]}
        with self.assertRaisesRegex(impr.ImportError_, "prefijo"):
            impr.build(None, selection, {"lugares": []}, NOW)

    def test_cuando_is_validated_like_destacado_hoy(self):
        with self.assertRaisesRegex(imp.ImportError_, "no existe"):
            imp.build(raw(cita(cuando=[{"desde": "02-30", "hasta": "03-01"}])), PLACES, NOW)

    def test_curated_fichas(self):
        # Las 17 fichas de DeBilbao (21-12-2026): con es y «Cuándo y dónde», sin nada que caduque
        # y solo con webs oficiales y estables (ni prensa, ni terceros, ni fichas de una edición).
        doc = json.loads(imp.CITAS.read_text(encoding="utf-8"))
        self.assertEqual(len(doc["citas"]), 17)
        banned = ("elcorreo.com", "radionervion.com", "bizkeliza.org", "rockthesport.com", "festhome.com",
                  "bbk.eus", "kulturklik.euskadi.eus")
        texts = []

        def collect(field):
            texts.extend(field.values())

        for point in doc["intro"]["puntos"]:
            collect(point["etiqueta"])
            collect(point["texto"])
        collect(doc["intro"]["titulo"])
        for item in doc["citas"]:
            with self.subTest(cita=item["id"]):
                self.assertTrue(item["apartados"])
                self.assertIn("cuando_donde", [a["clave"] for a in item["apartados"]])
                for field in (item["nombre"], item["cuando_texto"], *(a["texto"] for a in item["apartados"]),
                              *(e["texto"] for e in item["enlaces"])):
                    self.assertTrue(field.get("es"))
                    collect(field)
                for link in item["enlaces"]:
                    host = link["url"].split("/")[2]
                    self.assertTrue(link["url"].startswith("https://"))
                    self.assertFalse(any(host == d or host.endswith("." + d) for d in banned), link["url"])
                self.assertNotIn("web", item)
                self.assertNotIn("descripcion", item)
        for text in texts:
            self.assertIsNone(re.search(r"20\d\d|€|Quitado", text), text)
        # Sin enlaces: el de la agenda sale solo cuando el evento del año está publicado.
        without = sorted(i["id"] for i in doc["citas"] if not i["enlaces"])
        self.assertEqual(without, ["gau-zuria", "olentzero", "reyes", "santa-agueda"])

    def test_curated_list_matches_published_file(self):
        # site/planes/destacados.json es la importación de data/destacados.json, sin ids repetidos
        # con los demás planes.
        citas_raw = imp.CITAS.read_text(encoding="utf-8")
        places = json.loads(imp.PLACES.read_text(encoding="utf-8"))
        data, _ = imp.build(citas_raw, places, NOW, imp.taken_ids())
        imp.mark_existing_fichas(data, citas_raw, imp.FICHAS)
        published = json.loads(imp.OUT.read_text(encoding="utf-8"))
        self.assertEqual(published["planes"], data["planes"], "vuelve a importar: python3 pipeline/tools/importar_destacados.py")
        for plan in published["planes"]:
            self.assertTrue(plan["id"].startswith("cita-"))
            if plan["coords"] is not None:
                lugar = plan["coords_origen"].removeprefix("lugares.json:")
                self.assertEqual(plan["coords"], next(p["coords"] for p in places["lugares"] if p["id"] == lugar))


class FakeClient:
    """Wikidata con P18 y Commons con una foto CC BY; la miniatura es un JPEG con GPS."""

    def __init__(self, photo: bytes):
        self.photo = photo
        self.asked = []

    def entities(self, ids, props, languages="es|eu"):
        claims = {"Q1": {"P18": [{"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": "Foto.jpg"}}}]},
                  "Q2": {}}
        return {i: {"id": i, "claims": claims.get(i, {})} for i in ids}

    def imageinfo(self, files):
        self.asked += files
        page = {"title": "File:Foto.jpg", "imageinfo": [{
            "thumburl": "https://upload.wikimedia.org/thumb/Foto.jpg/960px-Foto.jpg",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Foto.jpg",
            "extmetadata": {"Artist": {"value": "<a href='//x'>Autora</a>"}, "LicenseShortName": {"value": "CC BY 4.0"},
                            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0"}}}]}
        return {f: page for f in files}

    def get(self, url, missing_ok=False):
        return self.photo


class PhotosTest(unittest.TestCase):
    def test_only_the_photo_without_metadata(self):
        raw_photo = GPS_JPEG.read_bytes()
        self.assertIn(b"Exif", raw_photo)
        items = [{"id": "cita-a", "qid": "Q1"}, {"id": "cita-b", "qid": "Q2"}, {"id": "cita-c", "qid": "Q1", "foto": False}]
        fichas, photos, lines = wm.collect_photos(items, FakeClient(raw_photo), "2026-12-21", clean=fotos_propias.strip_metadata)
        self.assertEqual(set(fichas), {"cita-a"})  # sin P18 o con foto: false, sin ficha
        ficha = fichas["cita-a"]
        self.assertIsNone(ficha["texto"])  # el texto es el nuestro, nunca el de Wikipedia
        self.assertIsNone(ficha["web"])
        self.assertEqual(ficha["foto"]["autor"], "Autora")
        self.assertEqual(ficha["foto"]["licencia"], "CC BY 4.0")
        self.assertEqual(ficha["foto"]["fuente_url"], "https://commons.wikimedia.org/wiki/File:Foto.jpg")
        data, name, *_ = photos["cita-a"]
        self.assertNotIn(b"Exif", data)
        self.assertTrue(name.startswith("cita-a-") and name.endswith(".jpg"))
        self.assertTrue(any("sin P18" in line for line in lines))

    def test_write_never_touches_other_plans(self):
        with tempfile.TemporaryDirectory() as tmp:
            fichas_dir, fotos_dir = Path(tmp) / "fichas", Path(tmp) / "fotos"
            fichas_dir.mkdir()
            fotos_dir.mkdir()
            for name in ("guggenheim.json", "cita-vieja.json"):
                (fichas_dir / name).write_text("{}", encoding="utf-8")
            for name in ("guggenheim-0123abcd.jpg", "cita-vieja-0123abcd.jpg"):
                (fotos_dir / name).write_bytes(b"x")
            imp.write_wikimedia({"cita-a": {"id": "cita-a"}}, {"cita-a": (b"y", "cita-a-89abcdef.jpg", 1, 1)}, fichas_dir, fotos_dir)
            self.assertEqual(sorted(p.name for p in fichas_dir.iterdir()), ["cita-a.json", "guggenheim.json"])
            self.assertEqual(sorted(p.name for p in fotos_dir.iterdir()), ["cita-a-89abcdef.jpg", "guggenheim-0123abcd.jpg"])
            # Y la importación de los Imprescindibles no borra las de las citas.
            impr.write_wikimedia({}, {}, fichas_dir, fotos_dir)
            self.assertEqual(sorted(p.name for p in fichas_dir.iterdir()), ["cita-a.json"])
            self.assertEqual(sorted(p.name for p in fotos_dir.iterdir()), ["cita-a-89abcdef.jpg"])

    def test_existing_ficha_only_with_same_qid(self):
        with tempfile.TemporaryDirectory() as tmp:
            fichas_dir = Path(tmp)
            (fichas_dir / "cita-santo-tomas.json").write_text(json.dumps({"qid": "Q1"}), encoding="utf-8")
            for qid, expected in (("Q1", True), ("Q2", False)):
                text = raw(cita(qid=qid))
                data, _ = imp.build(text, PLACES, NOW)
                lines = imp.mark_existing_fichas(data, text, fichas_dir)
                self.assertIs(data["planes"][0]["ficha"], expected)
                self.assertEqual(bool(lines), not expected)

    def test_main_writes_nothing_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "destacados.json"
            bad.write_text(raw(cita(lugar="no-existe")), encoding="utf-8")
            out = Path(tmp) / "out.json"
            self.assertEqual(imp.main(["--citas", str(bad), "--out", str(out)]), 1)
            self.assertFalse(out.exists())


NODE = shutil.which("node")
CITAS_JS = (ROOT / "site" / "js" / "citas.js").as_uri()


@unittest.skipUnless(NODE, "sin node: el orden de citas.js no se puede probar aquí")
class OrderJsTest(unittest.TestCase):
    def run_js(self, code: str):
        script = f"import * as c from '{CITAS_JS}';\nconst out = (() => {{ {code} }})();\nconsole.log(JSON.stringify(out));"
        result = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_days_until_with_windows_crossing_the_year(self):
        cases = {
            "same-day": ([{"desde": "12-21", "hasta": "12-21"}], "2026-12-21", 0),
            "reyes": ([{"desde": "01-05", "hasta": "01-05"}], "2026-12-21", 15),
            "inside": ([{"desde": "05-01", "hasta": "05-31"}], "2026-05-20", 0),
            "passed": ([{"desde": "05-01", "hasta": "05-31"}], "2026-06-01", 334),
            "crossing-dec": ([{"desde": "12-28", "hasta": "01-03"}], "2026-12-30", 0),
            "crossing-jan": ([{"desde": "12-28", "hasta": "01-03"}], "2027-01-02", 0),
            "crossing-after": ([{"desde": "12-28", "hasta": "01-03"}], "2027-01-04", 358),
            "two-windows": ([{"desde": "03-01", "hasta": "03-02"}, {"desde": "10-01", "hasta": "10-02"}], "2026-04-01", 183),
        }
        got = self.run_js(f"const cases = {json.dumps(cases)};"
                          " return Object.fromEntries(Object.entries(cases).map(([k, [w, d]]) => [k, c.daysUntil(w, d)]));")
        self.assertEqual(got, {k: v[2] for k, v in cases.items()})

    def test_published_list_order_on_santo_tomas(self):
        plans = json.loads((ROOT / "site" / "planes" / "destacados.json").read_text(encoding="utf-8"))["planes"]
        order = self.run_js(f"return c.byNext({json.dumps(plans)}, '2026-12-21').map((p) => p.cita);")
        # Hoy (21-12) Santo Tomás; luego Olentzero y, al cruzar el año, Reyes en los primeros puestos.
        self.assertEqual(order[:4], ["santo-tomas", "olentzero", "reyes", "santa-agueda"])
        self.assertEqual(sorted(order), sorted(p["cita"] for p in plans))

    def test_citas_today_from_agenda(self):
        events = [
            {"id": "a", "destacado": {"cita": "santo-tomas", "dias": ["2026-12-21"]}},
            {"id": "b", "destacado": {"cita": "olentzero", "dias": ["2026-12-23", "2026-12-24"]}},
            {"id": "c"},
        ]
        got = self.run_js(f"return [...c.citasToday({json.dumps(events)}, '2026-12-21')].map(([k, e]) => [k, e.id]);")
        self.assertEqual(got, [["santo-tomas", "a"]])
        got = self.run_js(f"return [...c.citasToday({json.dumps(events)}, '2026-12-22')];")
        self.assertEqual(got, [])

    def test_citas_soon_only_with_days_ahead(self):
        events = [
            {"id": "a", "destacado": {"cita": "santo-tomas", "dias": ["2026-12-21"]}},
            {"id": "b", "destacado": {"cita": "olentzero", "dias": ["2026-12-24", "2026-12-23"]}},
            {"id": "c", "destacado": {"cita": "reyes", "dias": ["2027-01-05"]}},
        ]
        soon = "return [...c.citasSoon({events}, '2026-12-21', {n})].map(([k, v]) => [k, v.event.id, v.day]);"
        # Con 0 (lo decidido), nada: solo «Hoy en la agenda», como antes.
        self.assertEqual(self.run_js(soon.format(events=json.dumps(events), n=0)), [])
        # Con 2, Olentzero (primer día, el 23); ni hoy (citasToday) ni Reyes (fuera del margen).
        self.assertEqual(self.run_js(soon.format(events=json.dumps(events), n=2)), [["olentzero", "b", "2026-12-23"]])
        self.assertEqual(len(self.run_js(soon.format(events=json.dumps(events), n=15))), 2)

    def test_event_link_days_ahead_is_zero(self):
        source = (ROOT / "site" / "js" / "planes.js").read_text(encoding="utf-8")
        self.assertIn("export const EVENT_LINK_DAYS_AHEAD = 0;", source)


if __name__ == "__main__":
    unittest.main()
