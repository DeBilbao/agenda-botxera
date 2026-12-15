"""Cola de lugares (pipeline/tools/cola_lugares.py, enlaces_mapas.py y osm_lugar.py). Sin red."""

import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import cola_lugares as cola  # noqa: E402
import enlaces_mapas as maps  # noqa: E402
import importar_imprescindibles as imp  # noqa: E402
import osm_lugar  # noqa: E402

FIXTURES = ROOT / "pipeline" / "tests" / "fixtures"
LINKS = json.loads((FIXTURES / "enlaces-mapas.json").read_text(encoding="utf-8"))["lugares"]
RDF = FIXTURES / "imprescindibles" / "lugares_interes_turistico.rdf"
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=ZoneInfo("Europe/Madrid"))
MUGI_GOOGLE = LINKS[0]["google"]


def body(enlace="", enlaces="", categoria="Bar", nota="", nota_eu="", fotos="", accion="Añadir o actualizar"):
    parts = [("Qué hacer", accion), ("Enlace del mapa", enlace), ("Otros enlaces", enlaces), ("Categoría", categoria),
             ("Por qué ir", nota), ("Por qué ir, en euskera", nota_eu), ("Fotos", fotos)]
    return "\n\n".join(f"### {label}\n\n{value or '_No response_'}" for label, value in parts)


def issue(number=7, login="DeBilbao", title="Lugar: Mugi", user_id=33664199, association="OWNER", **fields):
    return {"number": number, "title": title, "user": {"login": login, "id": user_id},
            "author_association": association, "labels": [{"name": "lugar-nuevo"}], "body": body(**fields)}


def short_links(table):
    """fetch_location falso: devuelve el destino guardado en las fixtures; falla con cualquier otro."""
    def fetch(url):
        if url not in table:
            raise AssertionError(f"petición inesperada: {url}")
        return table[url]
    return fetch


class FakeNominatim(osm_lugar.Nominatim):
    """Respuestas fijas de Nominatim por endpoint."""

    def __init__(self, search=None, reverse=None, lookup=None, portal=None):
        super().__init__(sleep=lambda s: None)
        self.answers = {"search": search or [], "reverse": reverse or {}, "lookup": lookup or [], "portal": portal or {}}
        self.asked = []

        def fetch(url):
            endpoint = url.split("?")[0].rsplit("/", 1)[-1]
            endpoint = "portal" if "layer=address" in url else endpoint
            self.asked.append(url)
            return self.answers[endpoint]
        self.fetch = fetch


MUGI_OSM = {"osm_type": "node", "osm_id": 4321, "lat": "43.2622900", "lon": "-2.9426500", "name": "Mugi",
            "namedetails": {"name": "Mugi", "name:eu": "Mugi Taberna"},
            "address": {"road": "Licenciado Poza kalea", "house_number": "55"},
            "extratags": {"website": "https://mugi.example", "opening_hours": "Mo-Fr 08:00-23:00; Sa,Su 10:00-24:00"}}


class FormTest(unittest.TestCase):
    def test_parse_body(self):
        fields = cola.parse_body(body(enlace="https://maps.app.goo.gl/x", nota="Pintxos\n de siempre"))
        self.assertEqual(fields["enlace"], "https://maps.app.goo.gl/x")
        self.assertEqual(fields["categoria"], "Bar")
        self.assertEqual(fields["enlaces"], "")
        self.assertEqual(cola.clean_text(fields["nota"]), "Pintxos de siempre")

    def test_body_is_plain_text(self):
        fields = cola.parse_body(body(nota="<script>alert(1)</script>\x00 $(rm -rf /) `x`"))
        # No se interpreta: se guarda tal cual, en una línea y sin caracteres de control (la web usa textContent).
        self.assertEqual(cola.clean_text(fields["nota"]), "<script>alert(1)</script> $(rm -rf /) `x`")
        with self.assertRaisesRegex(cola.QueueError, "pasa de 400"):
            cola.check_limits(cola.parse_body(body(nota="x" * 401)))

    def test_category(self):
        self.assertEqual(cola.category_of("Restaurante"), "restaurante")
        self.assertEqual(cola.category_of("Copas"), "copas")
        with self.assertRaises(cola.QueueError):
            cola.category_of("Discoteca")

    def test_only_allowed_authors(self):
        self.assertTrue(cola.is_allowed(issue()))
        self.assertFalse(cola.is_allowed(issue(login="cualquiera", user_id=1234)))
        self.assertFalse(cola.is_allowed({**issue(), "labels": []}))
        self.assertFalse(cola.is_allowed({**issue(), "pull_request": {}}))


class QueueGuardTest(unittest.TestCase):
    """El repositorio es público: cualquiera puede usar el formulario."""

    def test_foreign_issue_with_the_label_is_ignored(self):
        foreign = issue(number=9, login="alguien", user_id=555, association="NONE")
        self.assertFalse(cola.is_allowed(foreign))
        issues, notes = cola.screen([foreign, issue()])
        self.assertEqual([i["number"] for i in issues], [7])
        self.assertEqual(notes, ["ignoradas (no son de DeBilbao): #9"])

    def test_same_login_with_another_id(self):
        self.assertFalse(cola.is_allowed(issue(login="DeBilbao", user_id=99999999)))
        self.assertFalse(cola.is_allowed(issue(user_id="33664199")))  # el id es un número, no un texto
        self.assertFalse(cola.is_allowed({**issue(), "user": {"login": "DeBilbao"}}))

    def test_owner_association_required(self):
        for association in ("COLLABORATOR", "MEMBER", "CONTRIBUTOR", "NONE", None):
            self.assertFalse(cola.is_allowed(issue(association=association)), association)

    def test_at_most_ten_per_run(self):
        queue = [issue(number=n) for n in range(29, 17, -1)]  # 12, de la más nueva a la más antigua (como la API)
        issues, notes = cola.screen(queue)
        self.assertEqual([i["number"] for i in issues], list(range(18, 28)))
        self.assertEqual(notes, ["2 esperan a la siguiente pasada (máximo 10 por pasada)"])

    def test_comments_are_never_read(self):
        """Una incidencia propia con un comentario ajeno que cambia el enlace: solo cuenta el cuerpo."""
        own = {**issue(enlace=MUGI_GOOGLE["enlace"]), "comments": 1,
               "comments_url": "https://api.github.com/repos/DeBilbao/agenda-botxera/issues/7/comments"}
        foreign_comment = [{"user": {"login": "alguien", "id": 555}, "author_association": "NONE",
                            "body": "Enlace del mapa: https://www.google.com/maps/place/X/data=!3d43.25!4d-2.93"}]
        asked = []

        def opener(url):
            asked.append(url)
            return json.dumps([own] if url == cola.API_URL else foreign_comment).encode()
        issues, _ = cola.screen(cola.fetch_issues(opener))
        self.assertEqual(asked, [cola.API_URL])
        ctx = cola.Context(selection={"imprescindibles": []}, nominatim=FakeNominatim(search=[MUGI_OSM]),
                           fetch_location=short_links({MUGI_GOOGLE["enlace"]: MUGI_GOOGLE["final"]}))
        entry = cola.build_entry(ctx, issues[0], set())
        self.assertEqual(entry["osm"], "node/4321")
        self.assertNotEqual(entry["coords"], [43.25, -2.93])

    def test_links(self):
        links = cola.urls_in("Web: https://mugi.example/es. Wiki: https://es.wikipedia.org/wiki/Bilbao_La_Vieja "
                             "https://www.wikidata.org/wiki/Q123 http://inseguro.example")
        self.assertEqual(cola.wikidata_qid(links), "Q123")
        self.assertEqual(cola.wikipedia_article(links), ("es", "Bilbao La Vieja"))
        self.assertEqual(cola.official_web(links), "https://mugi.example/es")

    def test_ids(self):
        self.assertEqual(cola.unique_id("Café Iruña", {"cafe-iruna"}), "cafe-iruna-2")
        self.assertEqual(cola.title_name("Lugar:  Bar  Mugi "), "Bar Mugi")
        self.assertIsNone(cola.title_name("Lugar: "))
        self.assertEqual(cola.address_hint("Calle del Licenciado Poza, 55, 48013 Bilbao, Bizkaia, Spain"),
                         "Calle del Licenciado Poza, 55")


class LinksTest(unittest.TestCase):
    def test_google_fixtures_use_the_pin(self):
        for place in LINKS:
            with self.subTest(place=place["lugar"]):
                final, hops = maps.resolve(place["google"]["enlace"], short_links({place["google"]["enlace"]: place["google"]["final"]}))
                self.assertEqual(len(hops), 2)  # una redirección HTTP
                point = maps.point_from_url(final)
                self.assertTrue(point.exacto)
                self.assertTrue(imp.in_box((point.lat, point.lon)))

    def test_pin_wins_over_map_centre(self):
        point = maps.point_from_url(MUGI_GOOGLE["final"])
        self.assertEqual((point.lat, point.lon), (43.2623443, -2.9423699))  # !3d!4d, no @…,-2.9449448
        self.assertEqual(point.nombre, "Bar Mugi")
        centre = maps.point_from_url("https://www.google.com/maps/place/X/@43.26,-2.93,17z")
        self.assertFalse(centre.exacto)

    def test_apple(self):
        # Sin navegador, Apple no da coordenadas: la incidencia se queda abierta.
        final, _ = maps.resolve(LINKS[0]["apple"]["enlace"], short_links({LINKS[0]["apple"]["enlace"]: LINKS[0]["apple"]["final"]}))
        with self.assertRaisesRegex(maps.LinkError, "Apple no trae coordenadas"):
            maps.point_from_url(final)
        point = maps.point_from_url(LINKS[0]["apple_navegador"])
        self.assertEqual((point.lat, point.lon, point.nombre), (43.262236, -2.942679, "Mugi taberna"))
        self.assertTrue(point.direccion.startswith("Calle del Licenciado Poza, 55"))

    def test_osm(self):
        point = maps.point_from_url("https://www.openstreetmap.org/?mlat=43.26&mlon=-2.93#map=19/43.26/-2.93")
        self.assertEqual((point.lat, point.lon), (43.26, -2.93))
        self.assertEqual(maps.point_from_url("https://www.openstreetmap.org/node/4321").osm, "node/4321")

    def test_rejects(self):
        for url in ("https://example.com/maps/place/x", "https://www.google.com/search?q=bar", "ftp://maps.apple.com/x",
                    "https://maps.app.goo.gl.evil.example/x"):
            with self.subTest(url=url), self.assertRaises(maps.LinkError):
                maps.point_from_url(url)
        # Una redirección a otro host se corta.
        with self.assertRaisesRegex(maps.LinkError, "host no permitido"):
            maps.resolve("https://maps.app.goo.gl/x", short_links({"https://maps.app.goo.gl/x": "https://evil.example/"}))
        # Sin redirección (página con JavaScript), tampoco.
        with self.assertRaisesRegex(maps.LinkError, "no redirige"):
            maps.resolve("https://maps.app.goo.gl/x", short_links({"https://maps.app.goo.gl/x": None}))
        loop = {"https://goo.gl/a": "https://goo.gl/b", "https://goo.gl/b": "https://goo.gl/a"}
        with self.assertRaisesRegex(maps.LinkError, "redirecciones"):
            maps.resolve("https://goo.gl/a", short_links(loop))

    def test_consent_page_is_not_requested(self):
        consent = "https://consent.google.com/m?continue=" + __import__("urllib.parse").parse.quote(MUGI_GOOGLE["final"], safe="")
        final, hops = maps.resolve("https://maps.app.goo.gl/x", short_links({"https://maps.app.goo.gl/x": consent}))
        self.assertEqual(final, MUGI_GOOGLE["final"])


class OsmTest(unittest.TestCase):
    def test_match_within_100_m(self):
        nominatim = FakeNominatim(search=[MUGI_OSM])
        place = osm_lugar.complete(nominatim, (43.2623443, -2.9423699), ["Bar Mugi"])
        self.assertEqual(place.coords_origen, "osm:node/4321")
        self.assertEqual(place.direccion, "Licenciado Poza kalea, 55")
        self.assertEqual(place.nombre_eu, "Mugi Taberna")
        self.assertEqual(place.web, "https://mugi.example")
        self.assertEqual(place.horario, "Mo-Fr 08:00-23:00; Sa,Su 10:00-24:00")
        self.assertLess(place.osm_distancia_m, 100)
        self.assertIn("viewbox=", nominatim.asked[0])
        self.assertIn("extratags=1", nominatim.asked[0])

    def test_no_match_keeps_the_users_point(self):
        far = {**MUGI_OSM, "lat": "43.2650", "lon": "-2.9423699"}           # a 300 m
        other = {**MUGI_OSM, "name": "Otro bar", "namedetails": {"name": "Otro bar"}}
        nominatim = FakeNominatim(search=[far, other], reverse={"address": {"road": "Calle del Licenciado Poza", "house_number": "55"}})
        place = osm_lugar.complete(nominatim, (43.2623443, -2.9423699), ["Bar Mugi"])
        self.assertEqual(place.coords, (43.262344, -2.94237))
        self.assertEqual(place.coords_origen, "usuario:enlace-mapa")
        self.assertEqual(place.direccion, "Calle del Licenciado Poza, 55")
        self.assertIsNone(place.osm)

    def portal_case(self, road, meters):
        """Mugi en OSM sin número; el portal más cercano, en `road` y a `meters` al norte."""
        bare = {**MUGI_OSM, "address": {"road": "Licenciado Poza kalea"}}
        portal = {"lat": str(43.26229 + meters / 111_320), "lon": "-2.94265",
                  "address": {"road": road, "house_number": "57"}}
        nominatim = FakeNominatim(search=[bare], portal=portal)
        return osm_lugar.complete(nominatim, (43.2623443, -2.9423699), ["Bar Mugi"]), nominatim

    def test_portal_same_street_close(self):
        place, nominatim = self.portal_case("Calle Licenciado Poza", 12)
        self.assertEqual(place.direccion, "Licenciado Poza kalea, 57")
        self.assertEqual(place.direccion_origen, "osm-portal-cercano")
        self.assertIn("layer=address", nominatim.asked[-1])
        self.assertIn("zoom=18", nominatim.asked[-1])

    def test_portal_other_street(self):
        place, _ = self.portal_case("Calle Iparraguirre", 12)
        self.assertEqual(place.direccion, "Licenciado Poza kalea")
        self.assertEqual(place.direccion_origen, "osm")

    def test_portal_too_far(self):
        place, _ = self.portal_case("Calle Licenciado Poza", 40)
        self.assertEqual(place.direccion, "Licenciado Poza kalea")

    def test_no_portal_lookup_with_a_number(self):
        nominatim = FakeNominatim(search=[MUGI_OSM])
        place = osm_lugar.complete(nominatim, (43.2623443, -2.9423699), ["Bar Mugi"])
        self.assertEqual((place.direccion, place.direccion_origen), ("Licenciado Poza kalea, 55", "osm"))
        self.assertFalse(any("layer=address" in url for url in nominatim.asked))

    def test_more_osm_tags(self):
        tags = {"phone": "944 15 05 00", "cuisine": "pintxos;thai;Pinchos", "outdoor_seating": "yes", "wheelchair": "limited"}
        place = osm_lugar.complete(FakeNominatim(search=[{**MUGI_OSM, "extratags": tags}]), (43.2623443, -2.9423699), ["Mugi"])
        self.assertEqual(place.telefono, "+34 944 150 500")
        self.assertEqual(place.cocina, ["pintxos"])
        self.assertTrue(place.terraza)
        self.assertEqual(place.accesible, "parcial")
        bare = osm_lugar.complete(FakeNominatim(search=[{**MUGI_OSM, "extratags": {"phone": "+33 1 23 45 67 89",
                                                                                      "wheelchair": "no"}}]),
                                  (43.2623443, -2.9423699), ["Mugi"])
        self.assertEqual((bare.telefono, bare.cocina, bare.terraza, bare.accesible), (None, [], False, None))

    def test_every_cuisine_has_its_text(self):
        for lang in ("es", "eu"):
            texts = json.loads((ROOT / "site" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
            for cuisine in osm_lugar.CUISINES:
                self.assertIn(f"plan.cuisine.{cuisine}", texts, lang)

    def test_simple_hours_only(self):
        self.assertEqual(osm_lugar.simple_hours("Mo-Fr 09:00-14:00,17:00-20:00; Sa 10:00-14:00; Su off"),
                         "Mo-Fr 09:00-14:00,17:00-20:00; Sa 10:00-14:00; Su off")
        for value in ("24/7", "Mo-Fr 09:00-14:00; PH off", "sunrise-sunset", "Mo-Fr 9:00-14:00", "Jan-Mar Mo 10:00-12:00"):
            with self.subTest(value=value):
                self.assertIsNone(osm_lugar.simple_hours(value))

    def test_cache_and_limit(self):
        nominatim = FakeNominatim(search=[MUGI_OSM])
        nominatim.search("Mugi", (43.26, -2.94))
        nominatim.search("Mugi", (43.26, -2.94))
        self.assertEqual(len(nominatim.asked), 1)
        nominatim.max_requests = 1
        with self.assertRaisesRegex(osm_lugar.OsmError, "tope"):
            nominatim.search("Otro", (43.26, -2.94))


CATEDRAL = (43.25731, -2.92387)
CATEDRAL_LINK = f"https://www.google.com/maps/place/Catedral/data=!3d{CATEDRAL[0]}!4d{CATEDRAL[1]}"
PHOTO = "https://github.com/user-attachments/assets/0f3c2a1b-1111-4222-8333-944455556666"


def fake_download(url):
    if not url.startswith("https://github.com/user-attachments/assets/"):
        raise AssertionError(f"descarga inesperada: {url}")
    return url.encode()


def fake_process(raw):
    if raw.endswith(b"000000000000"):  # un adjunto que no es una imagen
        raise cola.fotos_propias.PhotoError("no es JPEG, PNG ni HEIC")
    return b"\xff\xd8" + raw + b"\xff\xd9", 1280, 960


class RunTest(unittest.TestCase):
    """De la incidencia a data/imprescindibles.json y site/planes/, en una carpeta temporal."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.selection_path = self.tmp / "imprescindibles-data.json"
        self.selection = {"_comentario": "x", "imprescindibles": [
            {"id": "catedral-santiago", "rdf": "CATEDRAL SANTIAGO", "categoria": "iglesia",
             "titulo": {"es": "Catedral de Santiago", "eu": "Santiago Katedrala"}, "direccion": "Plazuela de Santiago, 1"}]}
        self.selection_path.write_text(json.dumps(self.selection), encoding="utf-8")
        self.out = self.tmp / "site" / "imprescindibles.json"

    def run_queue(self, issues, nominatim, rdf_loader=lambda: RDF.read_bytes()):
        ctx = cola.Context(selection=json.loads(self.selection_path.read_text(encoding="utf-8")),
                           fetch_location=short_links({MUGI_GOOGLE["enlace"]: MUGI_GOOGLE["final"]}), nominatim=nominatim,
                           published={"catedral-santiago": list(CATEDRAL)}, download_photo=fake_download,
                           process_photo=fake_process)
        closed, wrote = cola.run(issues, ctx, rdf_loader=rdf_loader, places={"lugares": []}, now=NOW, out=self.out,
                                 selection_path=self.selection_path, fichas_dir=self.tmp / "fichas", fotos_dir=self.tmp / "fotos")
        return closed, wrote, ctx.log

    def test_end_to_end(self):
        bad = issue(number=8, title="Lugar: Lejos", enlace="https://example.com/x")
        good = issue(enlace=f"Bar Mugi\n{MUGI_GOOGLE['enlace']}", nota="Pintxos de siempre.", nota_eu="Betiko pintxoak.")
        closed, wrote, log = self.run_queue([good, bad], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual(closed, [7])
        self.assertTrue(wrote)
        self.assertIn("#8: host no permitido", "\n".join(log))
        entry = json.loads(self.selection_path.read_text(encoding="utf-8"))["imprescindibles"][-1]
        self.assertEqual(entry["id"], "mugi")
        self.assertEqual(entry["titulo"], {"es": "Mugi", "eu": "Mugi Taberna"})
        self.assertEqual(entry["fuente_incidencia"], 7)
        self.assertEqual(entry["osm"], "node/4321")
        published = json.loads(self.out.read_text(encoding="utf-8"))["planes"]
        self.assertEqual([p["id"] for p in published], ["catedral-santiago", "mugi"])
        self.assertEqual(published[1]["tipo"], "comer")
        self.assertEqual(published[1]["nota"], {"es": "Pintxos de siempre.", "eu": "Betiko pintxoak."})
        # Otra pasada con la misma incidencia (si el push falló): se cierra sin repetir el lugar.
        closed, wrote, _ = self.run_queue([good], FakeNominatim())
        self.assertEqual((closed, wrote), ([7], False))

    def test_basque_name_pending_review(self):
        bare = {**MUGI_OSM, "namedetails": {"name": "Mugi"}, "extratags": {}}
        self.run_queue([issue(enlace=MUGI_GOOGLE["enlace"])], FakeNominatim(search=[bare]))
        entry = json.loads(self.selection_path.read_text(encoding="utf-8"))["imprescindibles"][-1]
        self.assertEqual(entry["titulo"]["eu"], {"texto": "Mugi", "_revisar": True})
        self.assertNotIn("horario", entry)

    def test_out_of_bilbao_stays_open(self):
        madrid = "https://www.google.com/maps/place/X/@40.4,-3.7,17z/data=!3d40.4168!4d-3.7038"
        closed, wrote, log = self.run_queue([issue(enlace=madrid)], FakeNominatim())
        self.assertEqual((closed, wrote), ([], False))
        self.assertIn("fuera de Bilbao", "\n".join(log))

    def test_import_failure_writes_nothing(self):
        def broken():
            raise imp.ImportError_("RDF roto")
        before = self.selection_path.read_text(encoding="utf-8")
        closed, wrote, log = self.run_queue([issue(enlace=MUGI_GOOGLE["enlace"])], FakeNominatim(search=[MUGI_OSM]), broken)
        self.assertEqual((closed, wrote), ([], False))
        self.assertEqual(self.selection_path.read_text(encoding="utf-8"), before)
        self.assertFalse(self.out.exists())

    def published(self):
        return {p["id"]: p for p in json.loads(self.out.read_text(encoding="utf-8"))["planes"]}

    def selected(self, pid):
        return next(e for e in json.loads(self.selection_path.read_text(encoding="utf-8"))["imprescindibles"] if e["id"] == pid)

    def add_mugi(self, **fields):
        fields = {"enlace": MUGI_GOOGLE["enlace"], "nota": "Pintxos de siempre.", **fields}
        closed, wrote, log = self.run_queue([issue(**fields)], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([7], True), log)

    def test_web_pasted_wins_over_osm(self):
        self.add_mugi(enlaces="https://barmugi.example/")
        self.assertEqual(self.selected("mugi")["web"], "https://barmugi.example/")

    def test_photos_on_a_new_place(self):
        fotos = f"![IMG_1](https://github.com/user-attachments/assets/0f3c2a1b-1111-4222-8333-944455556666)\n" \
                f"<img alt=\"x\" src=\"https://github.com/user-attachments/assets/0f3c2a1b-1111-4222-8333-944455556667\">\n" \
                f"![rota](https://github.com/user-attachments/assets/0f3c2a1b-1111-4222-8333-000000000000)\n" \
                f"![fuera](https://example.com/a.jpg)"
        closed, wrote, log = self.run_queue([issue(enlace=MUGI_GOOGLE["enlace"], fotos=fotos)], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([7], True))
        text = "\n".join(log)
        self.assertIn("foto 3 descartada: no es JPEG, PNG ni HEIC", text)
        self.assertIn("1 enlace(s) del campo «Fotos» no son adjuntos de GitHub", text)
        photos = self.selected("mugi")["fotos_propias"]
        self.assertEqual(len(photos), 2)
        self.assertRegex(photos[0]["src"], r"^planes/fotos/mugi-[0-9a-f]{8}\.jpg$")
        self.assertEqual((photos[0]["autor"], photos[0]["licencia"]), ("Agenda Botxera", "CC BY 4.0"))
        for photo in photos:
            self.assertTrue((self.tmp / "fotos" / photo["src"].rsplit("/", 1)[1]).exists())
        self.assertEqual(self.published()["mugi"]["fotos_propias"][0]["licencia_url"],
                         "https://creativecommons.org/licenses/by/4.0/deed.es")

    def test_update_only_the_note(self):
        self.add_mugi()
        before = self.selected("mugi")
        update = issue(number=9, title="Lugar:", enlace=MUGI_GOOGLE["enlace"], categoria="", nota="Ahora con terraza.")
        closed, wrote, log = self.run_queue([update], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([9], True), log)
        after = self.selected("mugi")
        self.assertEqual(after["nota"], "Ahora con terraza.")
        self.assertEqual({k: v for k, v in after.items() if k != "nota"}, {k: v for k, v in before.items() if k != "nota"})
        self.assertIn("mugi actualizado (nota)", "\n".join(log))

    def test_failed_update_changes_nothing(self):
        self.add_mugi()
        before = self.selected("mugi")
        update = issue(number=9, title="Lugar:", enlace=MUGI_GOOGLE["enlace"], categoria="Discoteca", nota="Otra frase.")
        closed, wrote, log = self.run_queue([update], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([], False))
        self.assertIn("categoría desconocida", "\n".join(log))
        self.assertEqual(self.selected("mugi"), before)

    def test_two_candidates_stay_open(self):
        selection = json.loads(self.selection_path.read_text(encoding="utf-8"))
        for pid, lon in (("bar-a", -2.94236), ("bar-b", -2.94240)):
            selection["imprescindibles"].append({"id": pid, "titulo": {"es": pid, "eu": pid}, "categoria": "bar",
                                                 "direccion": "Calle X", "coords": [43.26234, lon],
                                                 "coords_origen": "usuario:enlace-mapa"})
        self.selection_path.write_text(json.dumps(selection), encoding="utf-8")
        link = "https://www.google.com/maps/place/X/data=!3d43.26234!4d-2.94238"
        closed, wrote, log = self.run_queue([issue(number=9, enlace=link, nota="x")],
                                            FakeNominatim(reverse={"address": {"road": "Calle X"}}))
        self.assertEqual((closed, wrote), ([], False))
        self.assertIn("más de un lugar ahí (bar-a, bar-b)", "\n".join(log))

    def test_neighbour_with_another_osm_object_is_a_new_place(self):
        self.add_mugi()
        neighbour = {**MUGI_OSM, "osm_id": 9999, "name": "Cork", "namedetails": {"name": "Cork"},
                     "lat": "43.2623800", "lon": "-2.9426500"}  # a ~10 m de Mugi
        link = "https://www.google.com/maps/place/Cork/data=!3d43.26238!4d-2.94265"
        closed, wrote, log = self.run_queue([issue(number=8, title="Lugar: Cork", enlace=link)],
                                            FakeNominatim(search=[neighbour]))
        self.assertEqual((closed, wrote), ([8], True), log)
        self.assertEqual(self.selected("cork")["osm"], "node/9999")

    def test_remove_a_queue_place(self):
        self.add_mugi(fotos=f"![a]({PHOTO})")
        photo = self.tmp / "fotos" / self.selected("mugi")["fotos_propias"][0]["src"].rsplit("/", 1)[1]
        (self.tmp / "fichas").mkdir(exist_ok=True)
        (self.tmp / "fichas" / "mugi.json").write_text("{}", encoding="utf-8")
        (self.tmp / "fotos" / "mugi-2-abcdef12.jpg").write_bytes(b"otro lugar")
        self.assertTrue(photo.exists())
        remove = issue(number=10, title="Lugar:", enlace=MUGI_GOOGLE["enlace"], categoria="", accion="Quitar")
        closed, wrote, log = self.run_queue([remove], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([10], True), log)
        self.assertNotIn("mugi", self.published())
        self.assertFalse(photo.exists())
        self.assertFalse((self.tmp / "fichas" / "mugi.json").exists())
        self.assertTrue((self.tmp / "fotos" / "mugi-2-abcdef12.jpg").exists())

    def test_rdf_place_is_not_removed(self):
        remove = issue(number=11, title="Lugar:", enlace=CATEDRAL_LINK, categoria="", accion="Quitar")
        closed, wrote, log = self.run_queue([remove], FakeNominatim(reverse={"address": {"road": "Plazuela de Santiago"}}))
        self.assertEqual((closed, wrote), ([], False))
        self.assertIn("Imprescindible del Ayuntamiento: no se quita", "\n".join(log))

    def test_edit_an_rdf_place_only_note_web_and_photos(self):
        edit = issue(number=12, title="Lugar: Otro nombre", enlace=CATEDRAL_LINK, categoria="Museo",
                     nota="Sube a la torre.", enlaces="https://catedral.example/", fotos=f"![a]({PHOTO})")
        closed, wrote, log = self.run_queue([edit], FakeNominatim(reverse={"address": {"road": "Plazuela de Santiago"}}))
        self.assertEqual((closed, wrote), ([12], True), log)
        plan = self.published()["catedral-santiago"]
        self.assertEqual(plan["nota"], {"es": "Sube a la torre."})
        self.assertEqual(plan["web"], "https://catedral.example/")
        self.assertEqual(len(plan["fotos_propias"]), 1)
        self.assertEqual((plan["categoria"], plan["titulo"]["es"]), ("iglesia", "Catedral de Santiago"))
        self.assertEqual(plan["fuente"], imp.FUENTE)
        entry = self.selected("catedral-santiago")
        self.assertNotIn("coords", entry)
        text = "\n".join(log)
        self.assertIn("la categoría de un Imprescindible del Ayuntamiento no se cambia", text)
        self.assertIn("el nombre de un Imprescindible del Ayuntamiento no se cambia", text)

    def test_new_photos_replace_the_old_ones(self):
        self.add_mugi(fotos=f"![a]({PHOTO})")
        old = self.tmp / "fotos" / self.selected("mugi")["fotos_propias"][0]["src"].rsplit("/", 1)[1]
        other = PHOTO[:-1] + "7"
        update = issue(number=13, title="Lugar:", enlace=MUGI_GOOGLE["enlace"], categoria="", fotos=f"![b]({other})")
        closed, _, log = self.run_queue([update], FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual(closed, [13], log)
        photos = self.selected("mugi")["fotos_propias"]
        self.assertEqual(len(photos), 1)
        self.assertFalse(old.exists())
        self.assertTrue((self.tmp / "fotos" / photos[0]["src"].rsplit("/", 1)[1]).exists())

    def test_simple_list_for_first_load(self):
        issues = cola.entries_from_simple([{"enlace": MUGI_GOOGLE["final"], "categoria": "bar", "titulo": "Mugi"}])
        closed, wrote, _ = self.run_queue(issues, FakeNominatim(search=[MUGI_OSM]))
        self.assertEqual((closed, wrote), ([], True))
        entry = json.loads(self.selection_path.read_text(encoding="utf-8"))["imprescindibles"][-1]
        self.assertNotIn("fuente_incidencia", entry)


class FormTemplateTest(unittest.TestCase):
    def test_labels_match_the_parser(self):
        text = (ROOT / ".github" / "ISSUE_TEMPLATE" / "nuevo-lugar.yml").read_text(encoding="utf-8")
        labels = [cola.plain(line.split(":", 1)[1].strip().strip('"')) for line in text.splitlines()
                  if line.strip().startswith("label:")]
        self.assertEqual(sorted(labels), sorted(cola.FIELDS))
        ids = [line.split(":", 1)[1].strip() for line in text.splitlines() if line.strip().startswith("id:")]
        self.assertEqual(sorted(ids), sorted(cola.FIELDS.values()))
        self.assertIn("lugar-nuevo", text)
        for cat in cola.CATEGORY_IDS:
            self.assertIn(f"- {cat.capitalize()}", text)


if __name__ == "__main__":
    unittest.main()
