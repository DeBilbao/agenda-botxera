"""Geocodificación: lugares curados, caché y Nominatim simulado (SPECS §4.5)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geocode import (  # noqa: E402
    Geocoder, accept_result, address_queries, deduce_place, find_place, in_bilbao, load_cache, load_places, place_key,
    places_in_text, postcode_of,
)

REPO_PLACES = Path(__file__).resolve().parents[2] / "data" / "lugares.json"


def event(lugar=None, direccion=None, distrito=None):
    return {
        "lugar": {"es": lugar, "eu": lugar} if lugar else None,
        "direccion": {"es": direccion, "eu": direccion} if direccion else None,
        "distrito": distrito,
    }


class FakeNominatim:
    def __init__(self, answers):
        self.answers = answers
        self.queries = []

    def __call__(self, query):
        self.queries.append(query)
        return self.answers.get(query, [])


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


PLACES = {
    "lugares": [
        {"id": "arriaga", "nombre": "Teatro Arriaga", "alias": ["Plaza Arriaga 1 48005 Bilbao"], "coords": [43.25947, -2.92501], "distrito": "Ibaiondo"},
        {"id": "pendiente", "nombre": "Jazzon Aretoa", "alias": [], "coords": None, "distrito": "Ibaiondo"},
    ]
}


def make_geocoder(answers=None, cache=None, offline=False, max_requests=30):
    tmp = tempfile.TemporaryDirectory()
    places_path = Path(tmp.name) / "lugares.json"
    places_path.write_text(json.dumps(PLACES), encoding="utf-8")
    clock = FakeClock()
    fetch = FakeNominatim(answers or {})
    geocoder = Geocoder(places=load_places(places_path), cache=cache or {}, offline=offline, fetch=fetch,
                        sleep=clock.sleep, clock=clock, today="2026-12-10", max_requests=max_requests)
    tmp.cleanup()
    return geocoder, fetch, clock


class PureFunctionsTest(unittest.TestCase):
    def test_place_key_ignores_case_accents_and_punctuation(self):
        self.assertEqual(place_key("Zirika!"), "zirika")
        self.assertEqual(place_key("Librería  Naubis"), "libreria naubis")
        self.assertEqual(place_key("IED Kunsthal. Ribera de Deusto, 17"), "ied kunsthal ribera de deusto 17")

    def test_bbox(self):
        self.assertTrue(in_bilbao(43.2594, -2.9250))
        self.assertFalse(in_bilbao(43.3183, -1.9812))  # Donostia

    def test_address_queries_reorder_municipal_particles(self):
        self.assertEqual(address_queries("Muelle Merced de la 1 48003 Bilbao"),
                         ["Muelle Merced de la 1 48003 Bilbao", "Muelle de la Merced 1, 48003 Bilbao"])
        self.assertEqual(address_queries("Plaza Arriaga 1 48005 Bilbao"), ["Plaza Arriaga 1 48005 Bilbao"])
        self.assertEqual(address_queries("Alameda Mazarredo, 33"), ["Alameda Mazarredo, 33, Bilbao"])

    def test_postcode(self):
        self.assertEqual(postcode_of("Calle Telleria 27 48004 Bilbao"), "48004")
        self.assertIsNone(postcode_of("Alameda Mazarredo, 33"))

    def test_accept_result(self):
        ok = {"lat": "43.2502623", "lon": "-2.8999363", "address": {"postcode": "48004"}}
        self.assertEqual(accept_result(ok, "48004"), [43.25026, -2.89994])
        self.assertIsNone(accept_result(ok, "48001"), "CP distinto")
        without_postcode = {"lat": "43.2502623", "lon": "-2.8999363", "address": {}}
        self.assertIsNone(accept_result(without_postcode, "48004"), "CP ausente con CP esperado")
        self.assertEqual(accept_result(without_postcode, None), [43.25026, -2.89994],
                         "sin CP esperado no se exige")
        self.assertIsNone(accept_result({"lat": "40.4", "lon": "-3.7"}, None), "fuera de Bilbao")
        self.assertIsNone(accept_result({"lat": "x"}, None))

    def test_broken_cache_is_rejected_as_a_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "geocache.json"
            self.assertEqual(load_cache(path), {})
            for raw in ("{", "[]", '{"consultas": []}', '{"consultas": {"x": null}}',
                        '{"consultas": {"x": {"coords": ["malo", -2.9]}}}'):
                with self.subTest(raw=raw):
                    path.write_text(raw, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_cache(path)

    def test_broken_cache_is_preserved_before_saving_a_new_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "geocache.json"
            path.write_text("{rota", encoding="utf-8")
            geocoder = Geocoder(places={}, cache={"nueva": {"coords": None}}, cache_changed=True,
                                cache_broken=True)
            geocoder.save_cache(path)
            self.assertEqual(path.with_name("geocache.json.rota").read_text(encoding="utf-8"), "{rota")
            self.assertEqual(load_cache(path), {"nueva": {"coords": None}})


class GeocoderTest(unittest.TestCase):
    def test_curated_place_by_address_or_name(self):
        geocoder, fetch, _ = make_geocoder()
        self.assertEqual(geocoder.locate(event("Arriaga Antzokia", "Plaza Arriaga 1 48005 Bilbao")), ([43.25947, -2.92501], "Ibaiondo"))
        self.assertEqual(geocoder.locate(event("TEATRO ARRIAGA")), ([43.25947, -2.92501], "Ibaiondo"))
        self.assertEqual(fetch.queries, [])

    def test_pending_curated_place_is_not_queried(self):
        geocoder, fetch, _ = make_geocoder()
        self.assertEqual(geocoder.locate(event("Jazzon Aretoa", distrito="Ibaiondo")), (None, "Ibaiondo"))
        self.assertEqual(fetch.queries, [])
        self.assertEqual(geocoder.unresolved, ["Jazzon Aretoa"])

    def test_nominatim_result_is_cached_and_not_repeated(self):
        answers = {"Calle Telleria 27 48004 Bilbao": [{"lat": "43.25026", "lon": "-2.89994", "address": {"postcode": "48004"}}]}
        geocoder, fetch, _ = make_geocoder(answers)
        e = event("Santana 27", "Calle Telleria 27 48004 Bilbao")
        self.assertEqual(geocoder.locate(e)[0], [43.25026, -2.89994])
        self.assertEqual(geocoder.locate(e)[0], [43.25026, -2.89994])
        self.assertEqual(len(fetch.queries), 1)
        self.assertTrue(geocoder.cache_changed)

    def test_failed_lookup_tries_variant_then_caches_null(self):
        geocoder, fetch, clock = make_geocoder()
        e = event("Bilborock", "Muelle Merced de la 1 48003 Bilbao")
        self.assertEqual(geocoder.locate(e), (None, None))
        self.assertEqual(len(fetch.queries), 2)
        self.assertEqual(clock.sleeps, [1.1], "1 petición por segundo como máximo")
        geocoder.locate(e)
        self.assertEqual(len(fetch.queries), 2, "la consulta fallida también se cachea")
        self.assertEqual(geocoder.unresolved, ["Bilborock"])

    def test_offline_uses_only_cache(self):
        cache = {place_key("Calle Telleria 27 48004 Bilbao"): {"coords": [43.25026, -2.89994]}}
        geocoder, fetch, _ = make_geocoder(cache=cache, offline=True)
        self.assertEqual(geocoder.locate(event("Santana 27", "Calle Telleria 27 48004 Bilbao"))[0], [43.25026, -2.89994])
        self.assertEqual(geocoder.locate(event("Otro", "Calle Nueva 1 48005 Bilbao"))[0], None)
        self.assertEqual(fetch.queries, [])
        self.assertFalse(geocoder.cache_changed)

    def test_request_limit_per_run(self):
        geocoder, fetch, _ = make_geocoder(max_requests=1)
        geocoder.locate(event("A", "Calle Uno 1 48005 Bilbao"))
        geocoder.locate(event("B", "Calle Dos 2 48005 Bilbao"))
        self.assertEqual(len(fetch.queries), 1)

    def test_network_error_does_not_break_or_cache(self):
        geocoder, _, _ = make_geocoder()
        def boom(query):
            raise OSError("sin red")
        geocoder.fetch = boom
        self.assertEqual(geocoder.locate(event("A", "Calle Uno 1 48005 Bilbao"))[0], None)
        self.assertEqual(geocoder.cache, {})

    def test_event_without_place_is_not_reported(self):
        geocoder, _, _ = make_geocoder()
        self.assertEqual(geocoder.locate(event()), (None, None))
        self.assertEqual(geocoder.unresolved, [])


DEDUCE_PLACES = {
    "lugares": [
        {"id": "arriaga", "nombre": "Teatro Arriaga", "alias": ["Arriaga Antzokia"], "coords": [43.25947, -2.92501]},
        {"id": "conservatorio", "nombre": "Conservatorio de Música Juan Crisóstomo de Arriaga",
         "alias": [], "coords": [43.27066, -2.94418]},
        {"id": "bilborock", "nombre": "Bilborock", "alias": [], "coords": [43.25576, -2.92875]},
        {"id": "ayuntamiento", "nombre": "Ayuntamiento de Bilbao", "alias": ["Bilboko Udala"],
         "coords": [43.26421, -2.92348], "deducir": False},
    ]
}


def deduce_index():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "lugares.json"
        path.write_text(json.dumps(DEDUCE_PLACES), encoding="utf-8")
        return load_places(path)


class DeducePlaceTest(unittest.TestCase):
    """Lugar deducido del título o la descripción (eventos de KulturKlik sin lugar)."""

    def setUp(self):
        self.index = deduce_index()

    def deduce(self, *texts):
        place = deduce_place(list(texts), self.index)
        return place["id"] if place else None

    def test_one_place_is_used(self):
        self.assertEqual(self.deduce("Concierto de Navidad", "El TEATRO ARRIAGA acogerá el concierto."), "arriaga")
        self.assertEqual(self.deduce("Bilborock: jam session"), "bilborock")
        # El mismo lugar nombrado varias veces o en las dos lenguas sigue siendo uno
        self.assertEqual(self.deduce("En el Teatro Arriaga…", "Arriaga Antzokian… Arriaga Antzokia"), "arriaga")

    def test_several_places_leave_it_without_place(self):
        self.assertIsNone(self.deduce("Gira: Bilborock el 12 y el Teatro Arriaga el 20"))
        self.assertIsNone(self.deduce("Bilborock", "Después, en el Teatro Arriaga"))

    def test_no_place_leaves_it_without_place(self):
        self.assertIsNone(self.deduce("Conciertos corales en los barrios de la villa"))
        self.assertIsNone(self.deduce(""))
        self.assertIsNone(deduce_place([], self.index))

    def test_only_whole_words(self):
        self.assertIsNone(self.deduce("Los bilborockeros de siempre"))

    def test_alias_inside_a_longer_one_does_not_count(self):
        text = "Recital en el Conservatorio de Música Juan Crisóstomo de Arriaga"
        self.assertEqual([p["id"] for p in places_in_text([text], self.index)], ["conservatorio"])
        self.assertEqual(self.deduce(text), "conservatorio")

    def test_organizer_place_counts_but_is_never_chosen(self):
        self.assertIsNone(self.deduce("El Ayuntamiento de Bilbao organiza el ciclo"))
        # Con otro lugar, son dos: no se sabe cuál es (organizador o lugar)
        self.assertIsNone(self.deduce("Recepción en el Ayuntamiento de Bilbao", "Entradas: Teatro Arriaga"))


class RepoPlacesTest(unittest.TestCase):
    def test_seed_file_is_valid_and_inside_bilbao(self):
        index = load_places(REPO_PLACES)  # lanza ValueError si hay coords fuera de Bilbao
        self.assertIn("guggenheim bilbao museoa", index)
        self.assertEqual(find_place(event("Museo Vasco"), index)["id"], "euskal-museoa")
        self.assertEqual(find_place(event(None, "Kaia Mesedeetako 1 48003 Bilbao"), index)["id"], "bilborock")

    def test_basque_place_name_is_used_for_deduction(self):
        index = load_places(REPO_PLACES)
        for name, place_id in (("Esperantza / Zazpikale", "zazpikale"),
                               ("Santos Justo y Pastor parrokia (Otxarkoaga)", "parroquia-santos-justo-pastor"),
                               ("Gizakundearen eliza (Atxuri)", "iglesia-encarnacion-atxuri")):
            with self.subTest(name=name):
                place = deduce_place([f"Kontzertua {name} izango da"], index)
                self.assertIsNotNone(place)
                self.assertEqual(place["id"], place_id)

    def test_repo_places_for_deduction(self):
        index = load_places(REPO_PLACES)
        text = "En el marco de Zinetxiki Zinemaldia, el Instituto Francés acogerá el 12 de diciembre una sesión especial."
        self.assertEqual(deduce_place([text], index)["id"], "institut-francais")
        self.assertIsNone(deduce_place(["El Ayuntamiento de Bilbao organiza de nuevo el ciclo"], index))
        # Alias exactos del feed de los lugares añadidos el 12-12
        for name, place_id in (("Hika Ateneo (Bilbao)", "hika-ateneo"), ("Areatza", "arenal"),
                               ("Abandoko Udaltegia (Barrainkua)", "centro-abando"),
                               ("Esperantza / Zazpikale (haur eta gazteentzako ekipamendua)", "zazpikale"),
                               ("Bilboko Liburutegia (Zurbaranbarri)", "biblioteca-zurbaranbarri"),
                               ("Castañoseko Udaltegia", "centro-castanos"),
                               ("Marra Galeria", "galeria-marra"),
                               ("Sala Kontainer. Jon Arróspide, 11", "sala-kontainer"),
                               ("Otxarkoaga. Los Santos Justo y Pastor parrokia", "parroquia-santos-justo-pastor")):
            self.assertEqual(find_place(event(name), index)["id"], place_id)


if __name__ == "__main__":
    unittest.main()
