"""Lugar y hora de la capa Eventos de GeoBilbao para eventos de KulturKlik sin lugar (SPECS §2.4, §4.5, §12).

Los eventos de prueba copian los de KulturKlik del 13-12-2026 (título, fechas, hora y lugar)
y se cruzan con la fixture de la capa descargada ese mismo día.
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import build_data  # noqa: E402
import clasificar_geobilbao  # noqa: E402
import geobilbao  # noqa: E402
from _support import without_step_summary  # noqa: E402
from geocode import Geocoder, in_bilbao, place_key  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LAYER = FIXTURES / "geobilbao" / "Eventos.json"
PERMITS = geobilbao.parse_permits(LAYER.read_bytes(), in_bilbao)
# Como en lugares.json (OSM)
PLACES = {place_key("Centro Municipal de Basurto"): {"nombre": "Centro Municipal de Basurto",
                                                     "coords": [43.259, -2.94875], "distrito": "Basurtu-Zorrotza"}}


def kk(title: str, start: str, end: str | None = None, hour: str | None = None, *, place: str | None = None,
       coords: list[float] | None = None, category: str = "teatro-danza", title_eu: str | None = None) -> dict:
    return {
        "id": title, "fuente": "kulturklik", "categoria": category,
        "titulo": {"es": title, "eu": title_eu or title},
        "lugar": {"es": place, "eu": place} if place else None, "direccion": None, "distrito": None,
        "coords": coords, "inicio": start, "fin": end or start,
        "hora_texto": hour, "hora_inicio": hour, "hora_fin": None,
        "descripcion_html": None, "varios_lugares": False, "lugar_deducido": False,
    }


# KulturKlik, 13-12-2026
MUSIKA_BERRIA = ("Musika Berria", "2026-12-29", "2026-12-31")
GAZTEDI = ("Dantza Plazetan 2026: Gaztedi Dantzari Taldea", "2026-12-24", None, "17:00")
IRUTASUN = ("Dantza Plazetan 2026: Irutasun Dantzari Taldea", "2026-12-26", None, "20:00")
ONDALAN = ("Dantza Plazetan 2026: Ondalan Erraldoien Konpartsa", "2026-12-31", None, "11:30")
ITURFEST = ("ITURFEST 2026 - Festival de Cultura Contemporánea de Iturralde", "2026-12-18", "2026-12-20")


def beti_jai_alai() -> dict:
    return kk("Dantza Plazetan 2026: Beti Jai Alai Dantzari Taldea", "2026-12-24", hour="18:00",
              place="Centro Municipal de Basurto", coords=[43.259, -2.94875])


def salbatzaile() -> dict:
    return kk("Dantza Plazetan 2026: Salbatzaile Dantza Taldea", "2026-12-26", hour="20:00", place="Plaza Santiago")


def locate(events: list[dict]) -> build_data.Report:
    report = build_data.Report()
    build_data.locate_events(events, Geocoder(places=PLACES, cache={}, offline=True), report, PERMITS)
    return report


class LayerTest(unittest.TestCase):
    def test_reads_only_place_time_and_title(self):
        self.assertEqual(len(PERMITS), 255)  # 257 registros, 2 sin geometría
        self.assertEqual(set(geobilbao.Permit.__dataclass_fields__), {"nombre", "lugar", "coords", "inicio", "fin"})

    def test_times_are_converted_from_utc(self):
        permit = next(p for p in PERMITS if p.lugar == "Altamira - Frontón")
        self.assertEqual(permit.inicio.strftime("%Y-%m-%d %H:%M"), "2026-12-26 20:00")  # 19:00Z

    def test_place_names(self):
        self.assertEqual(geobilbao.place_name("Espacio polivalente MUELLE CAMPA DE LOS INGLESES"),
                         "Muelle Campa de los Ingleses")
        self.assertEqual(geobilbao.place_name("Dirección postal: OTERO BLAS DE, 42"), "Blas de Otero, 42")
        self.assertEqual(geobilbao.place_name("Dirección postal: ITURRIBIDE, 22"), "Iturribide, 22")
        self.assertEqual(geobilbao.place_name("Espacio polivalente ALTAMIRA - FRONTÓN"), "Altamira - Frontón")

    def test_centroid(self):
        square = {"type": "Polygon", "coordinates": [[[-2.94, 43.26], [-2.93, 43.26], [-2.93, 43.27], [-2.94, 43.27], [-2.94, 43.26]]]}
        self.assertEqual(geobilbao.centroid(square), (43.265, -2.935))
        self.assertIsNone(geobilbao.centroid(None))

    def test_invalid_layer(self):
        with self.assertRaises(build_data.SourceError):
            geobilbao.parse_permits(b"<html>error</html>")

    def test_features_must_be_a_list(self):
        for features in (None, 7, "capas", {}):
            with self.subTest(features=features), self.assertRaises(build_data.SourceError):
                geobilbao.parse_permits(json.dumps({"features": features}).encode())

    def test_malformed_features_are_skipped(self):
        geometry = {"type": "Polygon", "coordinates": [[[-2.94, 43.26], [-2.93, 43.26],
                    [-2.93, 43.27], [-2.94, 43.27], [-2.94, 43.26]]]}
        valid = {"properties": {"Nombre": "PRUEBA", "Emplazamiento": "Espacio polivalente PLAZA",
                                "FechaInicioEvento": "2026-12-18T10:00:00Z",
                                "FechaFinEvento": "2026-12-18T12:00:00Z"}, "geometry": geometry}
        features = [None, 7, "permiso", {"properties": None}, {"properties": 7}, {"properties": "malo"},
                    {**valid, "geometry": "malo"},
                    {"properties": {**valid["properties"], "FechaInicioEvento": {}}, "geometry": geometry}, valid]
        permits = geobilbao.parse_permits(json.dumps({"features": features}).encode())
        self.assertEqual(len(permits), 1)
        self.assertEqual(permits[0].nombre, "PRUEBA")
        self.assertEqual(permits[0].coords, (43.265, -2.935))


class PlaceTest(unittest.TestCase):
    def assertPlaced(self, event: dict, place: str):
        self.assertEqual(event["lugar"], {"es": place, "eu": place})
        self.assertTrue(event["lugar_deducido"])
        self.assertTrue(in_bilbao(*event["coords"]))
        self.assertFalse(event["varios_lugares"])

    def test_musika_berria(self):
        event = kk(*MUSIKA_BERRIA, category="otros")
        locate([event])
        self.assertPlaced(event, "Muelle Campa de los Ingleses")
        self.assertIsNone(event["hora_inicio"])  # permiso de varios días: no da hora

    def test_dantza_plazetan(self):
        gaztedi, irutasun, ondalan = kk(*GAZTEDI), kk(*IRUTASUN), kk(*ONDALAN)
        report = locate([gaztedi, irutasun, ondalan, beti_jai_alai(), salbatzaile()])
        # Dos espacios a la vez cada día: el otro lo explica el grupo que ya tiene lugar
        self.assertPlaced(gaztedi, "Campa Basarrate")
        self.assertPlaced(irutasun, "Altamira - Frontón")
        self.assertPlaced(ondalan, "Blas de Otero, 42")
        self.assertEqual(len(report.geobilbao_placed), 3)

    def test_iturfest(self):
        # Festival: ya es de «Varios lugares» y no se toca
        festival = kk(*ITURFEST, category="festival")
        locate([festival])
        self.assertTrue(festival["varios_lugares"])
        self.assertIsNone(festival["coords"])
        # Sin categoría de festival: dos espacios en días distintos (Iturribide 22 y Prim 47) → varios lugares
        other = kk(*ITURFEST, category="otros")
        report = locate([other])
        self.assertTrue(other["varios_lugares"])
        self.assertIsNone(other["lugar"])
        self.assertEqual(report.geobilbao_multi, [ITURFEST[0]])

    def test_ambiguous_stays_without_place(self):
        # Sin el otro grupo, Gaztedi coincide con dos espacios a la misma hora
        event = kk(*GAZTEDI)
        report = locate([event])
        self.assertIsNone(event["lugar"])
        self.assertIsNone(event["coords"])
        self.assertFalse(event["varios_lugares"])
        self.assertEqual(report.geobilbao_ambiguous, [GAZTEDI[0]])

    def test_needs_same_day_and_hour(self):
        for event in (kk(GAZTEDI[0], "2026-12-25", hour="17:00"), kk(GAZTEDI[0], "2026-12-24", hour="12:00")):
            locate([event, beti_jai_alai()])
            self.assertIsNone(event["lugar"])

    def test_needs_two_words(self):
        # «Atxuri» y «Atxuriko» (ES y EU) son una sola palabra en común con las canchas de Atxuri
        event = kk("Ruta de los Belenes: La Encarnación de Atxuri", "2026-12-15", hour="11:00",
                   title_eu="Jaiotzen Ibilbidea: Atxuriko Enkarnazioa")
        locate([event])
        self.assertIsNone(event["lugar"])

    def test_long_events_are_skipped(self):
        # «Concierto de las bandas de la Escuela Municipal…» (15-12, Arenal) no ubica una temporada entera
        event = kk("Banda Municipal de Txistularis de Bilbao: temporada 2026-2027", "2026-10-07", "2027-04-14", "19:00")
        locate([event])
        self.assertIsNone(event["lugar"])

    def test_time_from_short_permit(self):
        event = kk("Alarde de euskal dantza", "2026-12-20")
        locate([event])
        self.assertPlaced(event, "Plaza Levante - Quiosco")
        self.assertEqual(event["hora_texto"], f"{event['hora_inicio']}-{event['hora_fin']}")
        self.assertIsNone(event["hora_texto_eu"])

    def test_events_with_place_are_untouched(self):
        event = beti_jai_alai()
        locate([event])
        self.assertEqual(event["lugar"]["es"], "Centro Municipal de Basurto")
        self.assertFalse(event["lugar_deducido"])


class PipelineTest(unittest.TestCase):
    XML = ["--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", str(FIXTURES / "AgendaMunicipal_eu.xml"),
           "--json", "", "--json-eu", ""]

    def run_build(self, layer: str, tmp: str) -> tuple[int, str]:
        out = Path(tmp) / "out" / "agenda.json"
        args = [*self.XML, "--kulturklik", str(FIXTURES / "kulturklik"), "--geobilbao", layer, "--out", str(out),
                "--offline", "--geocache", str(Path(tmp) / "cache.json"), "--today", "2026-12-11"]
        log = io.StringIO()
        with without_step_summary(), contextlib.redirect_stderr(log):
            code = build_data.main(args)
        return code, log.getvalue()

    def test_only_place_and_time_change(self):
        with tempfile.TemporaryDirectory() as with_layer, tempfile.TemporaryDirectory() as without:
            code, log = self.run_build(str(LAYER), with_layer)
            self.assertEqual(code, 0)
            self.assertIn("GeoBilbao (capa Eventos, 255 permisos)", log)
            self.assertEqual(self.run_build("", without)[0], 0)
            after = build_data.load_agenda(Path(with_layer) / "out" / "agenda.json")["eventos"]
            before = {e["id"]: e for e in build_data.load_agenda(Path(without) / "out" / "agenda.json")["eventos"]}
        self.assertEqual({e["id"] for e in after}, set(before))
        allowed = {"lugar", "coords", "distrito", "lugar_deducido", "varios_lugares", "hora_inicio", "hora_fin", "hora_texto", "hora_texto_eu"}
        changed = {e["id"]: {k for k in e if e[k] != before[e["id"]][k]} for e in after}
        self.assertTrue(any(changed.values()))
        for keys in changed.values():
            self.assertLessEqual(keys, allowed)

    def test_layer_down_still_publishes(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, log = self.run_build(str(Path(tmp) / "no-existe.json"), tmp)
            self.assertEqual(code, 0)
            self.assertIn("GeoBilbao", log)
            self.assertIn("Se continúa sin esta fuente", log)



class ClassifierTest(unittest.TestCase):
    """La herramienta de clasificación (pipeline/tools), base de la futura capa «En la calle»."""

    def test_reference_counts(self):
        names = clasificar_geobilbao.titulos(LAYER)
        counts = Counter(clasificar_geobilbao.referencia(n) for n in names)
        self.assertEqual(counts, {"kulturklik": 8, "xml": 1, "nuevo": 52, "dudoso": 11, "no_evento": 36})

    def test_general_rule_agrees_with_reference(self):
        expected = {"kulturklik": "evento", "xml": "evento", "nuevo": "evento", "dudoso": "dudoso", "no_evento": "no_evento"}
        differences = {n for n in clasificar_geobilbao.titulos(LAYER)
                       if clasificar_geobilbao.clasificar(n) != expected[clasificar_geobilbao.referencia(n)]}
        # Las dos ampliaciones de permiso de exposiciones que ya están en KulturKlik y en el XML
        self.assertEqual(differences, {'AMPLIACIÓN DE PERMISO DE LA OBRA "RAÍCES DEL OCÉANO"',
                                       "EXPOSICION GABARRA DEL ATHLETIC. AMPLIACION"})

if __name__ == "__main__":
    unittest.main()
