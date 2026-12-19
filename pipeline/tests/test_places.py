"""Lugar de cada evento en la agenda: «Varios lugares» y lugar deducido del texto (SPECS §4.5, §12)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
import normalize  # noqa: E402
from geocode import Geocoder, load_places  # noqa: E402

PLACES = {
    "lugares": [
        {"id": "institut-francais", "nombre": "Institut français de Bilbao", "alias": ["Instituto Francés"],
         "coords": [43.26714, -2.92685], "distrito": "Uribarri"},
        {"id": "sala-bbk", "nombre": "Sala BBK", "nombre_eu": "BBK Aretoa", "alias": [],
         "coords": [43.26189, -2.93082], "distrito": "Abando"},
        {"id": "arenal", "nombre": "El Arenal", "nombre_eu": "Areatza", "alias": ["Arenal"],
         "coords": [43.26079, -2.9234], "distrito": "Ibaiondo", "deducir": False},
        {"id": "bilborock", "nombre": "Bilborock", "alias": [], "coords": [43.25576, -2.92875], "distrito": "Ibaiondo"},
    ]
}


def geocoder() -> Geocoder:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "lugares.json"
        path.write_text(json.dumps(PLACES), encoding="utf-8")
        places = load_places(path)
    return Geocoder(places=places, cache={}, offline=True)


def event(eid, title, description=None, *, fuente="kulturklik", categoria="cine", lugar=None, direccion=None):
    return {
        "id": eid,
        "fuente": fuente,
        "categoria": categoria,
        "titulo": {"es": title, "eu": title},
        "descripcion_html": {"es": description, "eu": description} if description else None,
        "lugar": {"es": lugar, "eu": lugar} if lugar else None,
        "direccion": {"es": direccion, "eu": direccion} if direccion else None,
        "distrito": None,
        "coords": None,
        **build_data._PLACE_FLAGS_DEFAULT,
    }


def locate(*events):
    report = build_data.Report()
    build_data.locate_events(list(events), geocoder(), report)
    return report


class MultiVenueTest(unittest.TestCase):
    def test_festivals_without_place(self):
        self.assertTrue(build_data.is_multi_venue(event("1", "Programa Mendi Film Festival 2026", categoria="festival")))
        self.assertTrue(build_data.is_multi_venue(event("2", "Egitaraua Zinetika 2026", categoria="festival")))
        # Cualquier festival sin lugar, empiece o no por «Programa»
        self.assertTrue(build_data.is_multi_venue(event("3", "Zinetxiki 2026 - Festival", categoria="festival")))
        self.assertTrue(build_data.is_multi_venue(event("3b", "FAKA 2026 - Feria de Fanzine", categoria="festival")))
        # Las fiestas «Programa …» no son festival: no se marcan
        self.assertFalse(build_data.is_multi_venue(event("4", "Programa de Santo Tomás", categoria="fiestas")))
        # Una exposición dentro de un festival tampoco
        self.assertFalse(build_data.is_multi_venue(
            event("4b", 'Mendi Film Festival 2026: "CVCEPHOTO CONTEST 2026"', categoria="exposiciones")))
        # Con lugar, no son «varios lugares»
        self.assertFalse(build_data.is_multi_venue(event("5", "Programa Gizazinea 2026", categoria="festival",
                                                         lugar="Bilborock")))

    def test_parades_but_not_routes(self):
        parade = "Desfile Olentzero y Mari Domingi 2026 en Bilbao (recorrido y recepción)"
        self.assertTrue(build_data.is_multi_venue(event("1", parade, categoria="otros")))
        self.assertTrue(build_data.is_multi_venue(event("2", "Olentzeroren kalejira", categoria="otros")))
        # Cada entrada de la Ruta de los Belenes es una parada: no se marca
        self.assertFalse(build_data.is_multi_venue(
            event("3", "Ruta de los Belenes por Bilbao 2026/27: La Encarnación de Atxuri", categoria="otros")))
        # Con lugar, no
        self.assertFalse(build_data.is_multi_venue(event("4", "Desfile de moda", categoria="otros", lugar="Bilborock")))

    def test_municipal_programs_without_place(self):
        self.assertTrue(build_data.is_multi_venue(
            event("6", "Red de Caminantes de diciembre", fuente="ayuntamiento", categoria="programas")))
        self.assertFalse(build_data.is_multi_venue(
            event("7", "Visitas guiadas", fuente="ayuntamiento", categoria="programas", direccion="Plaza Ernesto Erkoreka 1")))
        self.assertFalse(build_data.is_multi_venue(event("8", "Exposición", fuente="ayuntamiento", categoria="exposiciones")))

    def test_flag_is_set_and_counted(self):
        program = event("1", "Programa Mendi Film Festival 2026", "Proyecciones en Bilborock", categoria="festival")
        report = locate(program)
        self.assertTrue(program["varios_lugares"])
        # No se deduce lugar de un programa, aunque la descripción nombre uno
        self.assertIsNone(program["lugar"])
        self.assertFalse(program["lugar_deducido"])
        self.assertEqual(report.multi_venue, 1)


class DeducedPlaceTest(unittest.TestCase):
    def test_one_place_in_description(self):
        e = event("1", "zinetxiki 2026: Sesión Especial Zinekin",
                  "<p>El <strong>Instituto Francés</strong> acogerá el 12 de diciembre una sesión especial.</p>")
        report = locate(e)
        self.assertEqual(e["lugar"], {"es": "Institut français de Bilbao", "eu": "Institut français de Bilbao"})
        self.assertTrue(e["lugar_deducido"])
        self.assertEqual((e["coords"], e["distrito"]), ([43.26714, -2.92685], "Uribarri"))
        self.assertEqual(report.deduced, [("zinetxiki 2026: Sesión Especial Zinekin", "Institut français de Bilbao")])

    def test_one_place_in_title_uses_basque_name(self):
        e = event("1", "Concierto de Navidad en la Sala BBK")
        locate(e)
        self.assertEqual(e["lugar"], {"es": "Sala BBK", "eu": "BBK Aretoa"})

    def test_landmark_is_never_deduced(self):
        # «… la iglesia de San Nicolás, en el Arenal …»: punto de referencia, no el lugar del evento
        e = event("1", "Ruta de los Belenes: La Encarnación de Atxuri",
                  "<p>Durante doce años, en el entorno de la iglesia de San Nicolás en el Arenal.</p>")
        locate(e)
        self.assertIsNone(e["lugar"])

    def test_several_places(self):
        e = event("1", "Gira", "<p>El 12 en Bilborock y el 20 en el Instituto Francés.</p>")
        locate(e)
        self.assertEqual((e["lugar"], e["coords"], e["lugar_deducido"]), (None, None, False))

    def test_no_place(self):
        e = event("1", "CANDLELIGHT Bilbao", "<p>Conciertos a la luz de las velas.</p>")
        report = locate(e)
        self.assertEqual((e["lugar"], e["coords"], e["lugar_deducido"]), (None, None, False))
        self.assertEqual(report.deduced, [])

    def test_no_deduction_for_parades_and_routes(self):
        parade = event("1", "Desfile Olentzero y Mari Domingi 2026 en Bilbao (recorrido y recepción)",
                       "<p>Recepción en Bilborock.</p>", categoria="otros")
        route = event("2", "Ruta guiada por el Casco Viejo", "<p>Antes, en Bilborock.</p>", categoria="otros")
        report = locate(parade, route)
        self.assertEqual((parade["lugar"], parade["varios_lugares"]), (None, True))
        self.assertEqual((route["lugar"], route["varios_lugares"], route["coords"]), (None, False, None))
        self.assertEqual(report.deduced, [])

    def test_only_kulturklik_without_place_and_not_festivals(self):
        municipal = event("1", "Charla", "<p>En Bilborock</p>", fuente="ayuntamiento")
        with_place = event("2", "Charla", "<p>En Bilborock</p>", lugar="Instituto Francés")
        festival = event("3", "ITURFEST 2026", "<p>Inauguración en Bilborock</p>", categoria="festival")
        locate(municipal, with_place, festival)
        self.assertIsNone(municipal["lugar"])
        self.assertEqual((with_place["lugar"]["es"], with_place["lugar_deducido"]), ("Instituto Francés", False))
        self.assertIsNone(festival["lugar"])


class ValidationAndSavedTest(unittest.TestCase):
    def test_flags_must_be_booleans(self):
        e = {**event("1", "X", lugar="Bilborock"), "inicio": "2026-12-12", "fin": "2026-12-12",
             "enlaces": {"es": [], "eu": []}, "imagenes": [], "idioma": None, "gratuito": None, "estado": None}
        agenda = {"version": 2, "generado": "2026-12-12T12:00:00+01:00", "fecha_feed": "2026-12-12", "fuente": {}, "eventos": [e]}
        self.assertEqual(build_data.validate_agenda(agenda), [])
        e["varios_lugares"] = "sí"
        self.assertTrue(any("varios_lugares" in err for err in build_data.validate_agenda(agenda)))

    def test_deduced_place_is_not_reused_as_municipal_data(self):
        # Si mañana no responde el feed municipal, el lugar deducido no pasa por dato del XML
        previous = {
            "version": 2, "generado": "2026-12-12T12:00:00+01:00", "fecha_feed": "2026-12-12", "fecha_ayuntamiento": "2026-12-12", "fuente": {},
            "eventos": [
                {**event("k1", "A", lugar="Institut français de Bilbao"), "lugar_deducido": True,
                 "ficha_url": {"es": "https://www.bilbao.eus/a", "eu": "https://www.bilbao.eus/a"}, "fin": "2026-12-31"},
                {**event("k2", "B", lugar="Bilborock"),
                 "ficha_url": {"es": "https://www.bilbao.eus/b", "eu": "https://www.bilbao.eus/b"}, "fin": "2026-12-31"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            build_data.write_agenda(previous, out)
            saved = build_data.saved_municipal(out, build_data.date(2026, 12, 13), build_data.Report())
        self.assertIsNone(saved.extras["k1"]["lugar"])
        self.assertEqual(saved.extras["k2"]["lugar"]["es"], "Bilborock")


class ProgramRuleTest(unittest.TestCase):
    """Programas y temporadas sin lugar: «Varios lugares», con la palabra en cualquier posición (SPECS §4.5)."""

    def test_title_rule(self):
        for title in ("Bilbao Gabonak 2026-2027: Programa Navidad en Bilbao",
                      "Kultur Gabonak 2026-2027 - Programa cultural de Navidad en Bilbao",
                      "Banda Municipal de Txistularis de Bilbao: temporada 2026-2027",
                      "Bilboko Udal Txistulari Banda: 2026-2027 denboraldia",
                      "Expodistrito 2026 (septiembre-diciembre)", "Gizazinea 2026: egitaraua"):
            self.assertTrue(normalize.is_program_title(title), title)
        for title in ("Programación de Navidad", "Concierto de Navidad en la Sala BBK", "Reprogramado", None):
            self.assertFalse(normalize.is_program_title(title), title)

    def test_programs_without_place_are_multi_venue(self):
        cases = [
            event("1", "Bilbao Gabonak 2026-2027: Programa Navidad en Bilbao", "<p>Luces en todos los barrios.</p>",
                  categoria="otros"),
            # La descripción nombra dos lugares: no se deduce ninguno
            event("2", "Banda Municipal de Txistularis de Bilbao: temporada 2026-2027",
                  "<p>Conciertos en Bilborock y en el Instituto Francés.</p>", categoria="otros"),
            event("3", "Expodistrito 2026 (septiembre-diciembre)", categoria="otros"),
        ]
        report = locate(*cases)
        for e in cases:
            self.assertEqual((e["lugar"], e["coords"], e["varios_lugares"]), (None, None, True), e["titulo"]["es"])
        self.assertEqual(report.multi_venue, 3)

    def test_one_place_in_text_wins(self):
        # Una temporada que nombra un solo lugar conocido se ubica allí, no en «Varios lugares»
        e = event("1", "Bilborock: temporada 2026-2027", "<p>Conciertos de otoño.</p>", categoria="musica")
        locate(e)
        self.assertEqual((e["lugar"]["es"], e["varios_lugares"], e["lugar_deducido"]), ("Bilborock", False, True))

    def test_not_applied(self):
        with_place = event("1", "Programa Gizazinea 2026", lugar="Bilborock", categoria="festival")
        with_address = event("2", "Temporada de visitas", direccion="Plaza Ernesto Erkoreka 1", categoria="otros")
        municipal = event("3", "Programa de visitas", fuente="ayuntamiento", categoria="otros")
        plain = event("4", "Concierto de Navidad", categoria="musica")
        locate(with_place, with_address, municipal, plain)
        for e in (with_place, with_address, municipal, plain):
            self.assertFalse(e["varios_lugares"], e["titulo"]["es"])


class NativityRouteTest(unittest.TestCase):
    """«Ruta de los Belenes»: cada entrada es un solo belén, así que sí se deduce su lugar (SPECS §4.5)."""

    def test_title_rule(self):
        for title in ("Ruta de los Belenes por Bilbao 2026/27: La Encarnación de Atxuri",
                      "RUTA de los BELENES por BILBAO 2026/27 en la Casa Misericordia",
                      "2026/27 Bilboko Jaiotzen Ibilbidea: Atxuriko Gizakundea",
                      "JAIOTZEN IBILBIDEA BILBON 2026/27: Erruki-etxea"):
            self.assertFalse(normalize.is_route_title(title), title)
        for title in ("Ruta guiada por el Casco Viejo", "Bilboko ibilbidea", "Rutas por los belenes de Bizkaia",
                      "Desfile Olentzero (recorrido y recepción)"):
            self.assertTrue(normalize.is_route_title(title), title)

    def test_one_place_is_deduced(self):
        e = event("1", "Ruta de los Belenes por Bilbao 2026/27 en la Sala BBK", "<p>Belén napolitano.</p>",
                  categoria="otros")
        locate(e)
        self.assertEqual((e["lugar"]["es"], e["lugar_deducido"], e["varios_lugares"]), ("Sala BBK", True, False))

    def test_several_places_are_not(self):
        e = event("1", "Ruta de los Belenes por Bilbao 2026/27 en la Sala BBK",
                  "<p>Antes estuvo en Bilborock.</p>", categoria="otros")
        locate(e)
        self.assertEqual((e["lugar"], e["coords"], e["varios_lugares"]), (None, None, False))

    def test_other_routes_still_not_deduced(self):
        e = event("1", "Ruta guiada por la Sala BBK", categoria="otros")
        locate(e)
        self.assertIsNone(e["lugar"])



class ConfirmedPlacesTest(unittest.TestCase):
    """Lugares con dirección confirmada por el usuario (13-12-2026), con el lugares.json real."""

    @classmethod
    def setUpClass(cls):
        cls.places = load_places(Path(__file__).resolve().parents[2] / "data" / "lugares.json")

    def locate_real(self, e):
        geocoder = Geocoder(places=self.places, cache={}, offline=True)
        build_data.locate_events([e], geocoder, build_data.Report())
        return geocoder

    def test_museo_nacionalismo_vasco(self):
        # Texto exacto de KulturKlik, en ES y EU
        e = event("1", "Exposición semitemporal", lugar="Museo del Nacionalismo Vasco", categoria="exposiciones")
        e["lugar"]["eu"] = "Euskal Abertzaletasunaren Museoa"
        self.locate_real(e)
        self.assertEqual(e["coords"], [43.26317, -2.9277])
        # Deducido del texto
        deduced = event("2", "Visita guiada", "<p>En el Museo del Nacionalismo Vasco, a las 18:00.</p>", categoria="otros")
        self.locate_real(deduced)
        self.assertEqual((deduced["lugar"], deduced["lugar_deducido"]),
                         ({"es": "Museo del Nacionalismo Vasco", "eu": "Euskal Abertzaletasunaren Museoa"}, True))

    def test_txalainak_is_deduced_in_askabide(self):
        # Descripción real de KulturKlik (19-12-2026): no necesita corrección a mano.
        e = event("2026121712104687", "TXALAINAK",
                  "<p>El 19 de diciembre la banda tributo a Hertzainak <strong>Txalainak </strong>actuará en Askabide.</p>",
                  categoria="musica")
        self.locate_real(e)
        self.assertEqual(e["lugar"], {"es": "Askabide", "eu": "Askabide"})
        self.assertTrue(e["lugar_deducido"])
        self.assertEqual(e["coords"], [43.25587, -2.93186])
        self.assertEqual(e["distrito"], "Ibaiondo")

    def test_uribitarte40(self):
        # Texto exacto de KulturKlik: el lugar se reconoce, pero aún no tiene coordenadas
        e = event("1", "Registros personales", lugar='Sala de exposiciones "URIBITARTE40" (BilbaoArte)',
                  categoria="exposiciones")
        geocoder = self.locate_real(e)
        self.assertIsNone(e["coords"])
        # Sale en el log entre los lugares sin coordenadas (y no se pregunta a Nominatim)
        self.assertEqual(geocoder.unresolved, ['Sala de exposiciones "URIBITARTE40" (BilbaoArte)'])
        self.assertEqual(geocoder.requests, 0)
        # Deducido del texto: se elige el lugar (exactamente uno), sin coordenadas
        deduced = event("2", "Charla de clausura", "<p>En la sala URIBITARTE40.</p>", categoria="otros")
        self.locate_real(deduced)
        self.assertEqual((deduced["lugar"]["es"], deduced["lugar_deducido"], deduced["coords"]),
                         ("Sala URIBITARTE40 (BilbaoArte)", True, None))


if __name__ == "__main__":
    unittest.main()
