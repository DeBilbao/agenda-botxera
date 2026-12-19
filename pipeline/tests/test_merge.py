"""Fusión XML municipal + KulturKlik (SPECS §4).

Fixtures: XML municipal del 10-12-2026 y KulturKlik descargado el 11-12-2026
(trae diciembre entero, así que con --today 2026-12-10 se solapan).
"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_data  # noqa: E402
from _support import without_step_summary  # noqa: E402
from match import match_score, match_sources, same_place, title_score  # noqa: E402
from normalize import clean_kk_title, kk_free, kk_language, merge_status, split_sold_out, split_status  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
XML_ARGS = ["--es", str(FIXTURES / "AgendaMunicipal.xml"), "--eu", str(FIXTURES / "AgendaMunicipal_eu.xml"),
            "--json", str(FIXTURES / "EventosInfoBilbao.json"), "--json-eu", str(FIXTURES / "EventosInfoBilbao_eu.json")]
MUNICIPALITY_COORDS = [43.256963, -2.923441]


def run(*args: str) -> int:
    if "--geobilbao" not in args:  # los tests no salen a la red
        args += ("--geobilbao", "")
    with without_step_summary(), contextlib.redirect_stderr(io.StringIO()):
        return build_data.main(list(args))


def kk_by_id(*ids: str) -> dict[str, dict]:
    """Eventos en bruto de las fixtures de KulturKlik, por id."""
    found = {}
    for path in sorted((FIXTURES / "kulturklik").iterdir()):
        for item in json.loads(path.read_bytes())["items"]:
            if item["id"] in ids:
                found[item["id"]] = item
    return found


def kk_items(*names: str) -> dict[str, dict]:
    """Eventos en bruto de las fixtures de KulturKlik, por nameEs."""
    found = {}
    for path in sorted((FIXTURES / "kulturklik").iterdir()):
        for item in json.loads(path.read_bytes())["items"]:
            if item["nameEs"] in names:
                found[item["nameEs"]] = item
    return found


def event(eid, title, start, end=None, place=None, hour=None):
    return {"id": eid, "titulo": {"es": title, "eu": title}, "lugar": {"es": place, "eu": place} if place else None,
            "inicio": start, "fin": end or start, "hora_texto": hour, "horas_dia": None}


class KkTitleTest(unittest.TestCase):
    def test_status_marks_es_and_eu(self):
        self.assertEqual(split_status("(APLAZADO) Piter Pardo"), ("Piter Pardo", "aplazado"))
        self.assertEqual(split_status("(ATZERATUTA) Piter Pardo"), ("Piter Pardo", "aplazado"))
        self.assertEqual(split_status("(cancelado) CAMIN"), ("CAMIN", "cancelado"))
        self.assertEqual(split_status("(bertan behera) CAMIN"), ("CAMIN", "cancelado"))
        self.assertEqual(split_status("Concierto (aplazado el anterior)"), ("Concierto (aplazado el anterior)", None))

    def test_noise_is_removed(self):
        cases = {
            ("(APLAZADO) Entradas Álex Fernández (10 de diciembre - Bilbao)", "Teatro Campos Elíseos"): ("Álex Fernández", "aplazado"),
            ("(ATZERATUTA) Álex Fernández (abenduak 10 - Bilbao)", None): ("Álex Fernández", "aplazado"),
            ("Hard GZ (10 y 11 de diciembre - Bilbao)", "Santana 27 - Fever"): ("Hard GZ", None),
            ("Entradas Concierto Lia Kali (19 diciembre - Bilbao)", None): ("Concierto Lia Kali", None),
            ("Entradas Les Testarudes (D8 Sorkuntza Faktoria)", "D8 Sorkuntza Faktoria"): ("Les Testarudes", None),
            ("(bertan behera) CAMIN (Santana 27)", "Santana 27 - Fever"): ("CAMIN", "cancelado"),
            ('Chares y Teresa: "Aquí hay match" (Biilbao)', "Teatro Campos Elíseos"): ('Chares y Teresa: "Aquí hay match"', None),
        }
        for (raw, place), expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(clean_kk_title(raw, place), expected)

    def test_meaningful_text_is_kept(self):
        self.assertEqual(clean_kk_title('"Uhinak", exposición de Ra Asensi (visitas guiadas)', "Museo Vasco Bilbao")[0],
                         '"Uhinak", exposición de Ra Asensi (visitas guiadas)')
        self.assertEqual(clean_kk_title('Ciclo Emergentes 2026: "NORK IN DARK?"')[0], 'Ciclo Emergentes 2026: "NORK IN DARK?"')

    def test_price_and_language(self):
        self.assertIs(kk_free("Gratis"), True)
        self.assertIs(kk_free("Doan"), True)
        self.assertIs(kk_free("23 / 25 €"), False)
        self.assertIsNone(kk_free("Inscripción"))
        self.assertIsNone(kk_free(None))
        self.assertEqual([kk_language(c) for c in ("ES", "EU", "bl", "NA", "VI", "OO", "VS", None)],
                         ["es", "eu", "bilingue", None, None, None, None, None])


class SoldOutTest(unittest.TestCase):
    """Entradas agotadas. Los precios son los casos reales de las fixtures de KulturKlik."""

    def test_real_prices(self):
        cases = {
            "15 € (AGOTADAS)": ("15 €", True),
            "15 € (AGORTUTA)": ("15 €", True),
            "20 € (agotadas)": ("20 €", True),
            "20 € (agortuta)": ("20 €", True),
            "59 / 98 € (AGOTADAS)": ("59 / 98 €", True),
            "Agotadas": (None, True),
            "AGORTUTA": (None, True),
            # Un pase agotado de varios: el evento no se marca y el precio queda tal cual
            "27 / 32 € (viernes AGOTADAS)": ("27 / 32 € (viernes AGOTADAS)", False),
            "27 / 32 € (ostirala AGORTUTA)": ("27 / 32 € (ostirala AGORTUTA)", False),
            "10 / 12 €": ("10 / 12 €", False),
            None: (None, False),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(split_sold_out(raw), expected)

    def test_titles(self):
        cases = {
            "Soen (SOLD OUT)": ("Soen", "agotado"),
            "[AGOTADO] Soen": ("Soen", "agotado"),
            "SOLD OUT - Soen": ("Soen", "agotado"),
            "Soen - ¡AGOTADAS!": ("Soen", "agotado"),
            "Entradas Soen (AGOTADAS) (10 de diciembre - Bilbao)": ("Soen", "agotado"),
            "(APLAZADO) Soen (AGOTADAS)": ("Soen", "aplazado"),  # el estado más grave
            # Sin marca suelta: no es una marca
            "Tiempo agotado": ("Tiempo agotado", None),
            "Agotadas las entradas del viernes": ("Agotadas las entradas del viernes", None),
            "Sold Out": ("Sold Out", None),  # un título que es solo la palabra
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(clean_kk_title(raw), expected)

    def test_merge_status(self):
        self.assertEqual(merge_status("agotado", "cancelado", None), "cancelado")
        self.assertEqual(merge_status(None, "agotado"), "agotado")
        self.assertIsNone(merge_status(None, None))

    def test_fixture_events(self):
        items = kk_by_id("2026110214205584", "2026071313364037", "2025122319500609", "2026042115142915")
        report = build_data.Report()
        ibil = build_data.build_kk_event(items["2026110214205584"], report)  # 15 € (AGOTADAS)
        self.assertEqual((ibil["estado"], ibil["precio"]), ("agotado", {"es": "15 €", "eu": "15 €"}))
        self.assertIs(ibil["gratuito"], False)
        mala = build_data.build_kk_event(items["2026071313364037"], report)  # «Agotadas», sin importe
        self.assertEqual((mala["estado"], mala["precio"]), ("agotado", None))
        hard = build_data.build_kk_event(items["2025122319500609"], report)  # viernes AGOTADAS
        self.assertIsNone(hard["estado"])
        self.assertEqual(hard["precio"]["es"], "27 / 32 € (viernes AGOTADAS)")
        ruper = build_data.build_kk_event(items["2026042115142915"], report)  # 20 € (agotadas), con prefijo
        self.assertEqual((ruper["estado"], ruper["precio"]["eu"]), ("agotado", "20 €"))


class MatchRulesTest(unittest.TestCase):
    JAZZ = "Jazz kontzertua. Bilbaina Jazz Club. BJC. Víctor de Diego quartet. / Jazz kontzertua. Bilbaina Jazz Club. BJC. Thalatha."

    def test_title_score(self):
        self.assertEqual(title_score("THALATHA", self.JAZZ), (1.0, 1))
        self.assertGreaterEqual(title_score('Victor de Diego: "Haize berriak"', self.JAZZ)[0], 0.85)  # por lo de antes de «:»
        self.assertGreaterEqual(title_score('Ciclo Emergentes 2026: "NORK IN DARK?"', "Teatro. “Nork in dak?”. Zuz.")[0], 0.85)
        self.assertLess(title_score('Presentación de libro: "En castellano"', "Presentación del libro. Blas de Otero")[0], 0.6)

    def test_same_place(self):
        self.assertTrue(same_place("Santana 27", "Santana 27 - Fever"))
        self.assertTrue(same_place("Kafe Antzokia", "Bilboko Kafe Antzokia"))
        self.assertTrue(same_place("Hika Ateneo", "Hika Ateneo (Bilbao)"))
        self.assertFalse(same_place("Teatro Arriaga", "Teatro Campos Elíseos"))
        self.assertIsNone(same_place(None, "Bilborock"))

    def test_kk_event_must_start_inside_municipal_dates(self):
        municipal = event("m", "Conciertos corales de Navidad. Andre Berri Abesbatza", "2026-12-10")
        next_day = event("k", "Conciertos Corales de Navidad 2026: Andre Berri Abesbatza", "2026-12-11")
        self.assertIsNone(match_score(municipal, next_day))
        # Un día de margen antes del inicio: «Uhinak» empieza el 08-07 en KulturKlik y el 09-07 en el XML
        expo = event("m2", "EUSKAL MUSEOA. Ra Asensi. ”Uhinak / Ondas”.", "2026-07-09", "2026-12-28", "Museo Vasco")
        self.assertIsNotNone(match_score(expo, event("k2", '"Uhinak", exposición', "2026-07-08", "2026-12-28", "Museo Vasco Bilbao")))

    def test_different_place_never_matches(self):
        municipal = event("m", "Kontzertua. Merino.", "2026-12-10", place="Cotton Club Bilbao", hour="20:30")
        self.assertIsNone(match_score(municipal, event("k", "Merino", "2026-12-10", place="Kafe Antzokia", hour="20:30")))

    def test_single_word_title_without_place_needs_the_hour(self):
        municipal = event("m", "Teatro. “Compasión”. Gabriela Arranz.", "2026-12-10", "2026-12-12", hour="19:30")
        self.assertIsNotNone(match_score(municipal, event("k", '"COMPASIÓN"', "2026-12-10", place="Pabellón 6", hour="19:30")))
        self.assertIsNone(match_score(municipal, event("k", '"COMPASIÓN"', "2026-12-10", place="Pabellón 6", hour="21:00")))

    def test_same_place_day_and_hour_is_a_weak_match(self):
        municipal = event("m", "Kontzertua. Etzakit.", "2026-12-10", place="Kafe Antzokia", hour="21:30")
        self.assertEqual(match_score(municipal, event("k", "Etzatik", "2026-12-10", place="Bilboko Kafe Antzokia", hour="21:30"))[1],
                         "lugar, día y hora")

    def test_hours_are_compared_on_the_same_day(self):
        # Municipal: 18:00 el día 10 y 20:00 el 11 en el teatro (SPECS §12, 18-12-2026)
        hours = "Día 10, 18:00. Día 11, 20:00"
        municipal = event("m", "Teatro. “Una cosa”.", "2026-12-10", "2026-12-11", "Teatro Arriaga", hours)
        municipal["horas_dia"] = {"2026-12-10": ["18:00"], "2026-12-11": ["20:00"]}
        other_day = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga", hour="18:00")
        self.assertIsNone(match_score(municipal, other_day))
        same_day = event("k", "Otra función distinta", "2026-12-10", place="Teatro Arriaga", hour="18:00")
        self.assertEqual(match_score(municipal, same_day)[1], "lugar, día y hora")
        right_hour = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga", hour="20:00")
        self.assertEqual(match_score(municipal, right_hour)[1], "lugar, día y hora")
        # Título de una palabra sin lugar: también la hora de ese día
        one_word = event("m2", "Teatro. “Compasión”.", "2026-12-10", "2026-12-11", hour=hours)
        one_word["horas_dia"] = municipal["horas_dia"]
        self.assertIsNone(match_score(one_word, event("k", '"COMPASIÓN"', "2026-12-11", place="Pabellón 6", hour="18:00")))
        self.assertIsNotNone(match_score(one_word, event("k", '"COMPASIÓN"', "2026-12-10", place="Pabellón 6", hour="18:00")))

    def test_partial_day_hours_do_not_use_other_days(self):
        hours = "Día 10, 18:00. Días 11 y 12, 20:00"
        municipal = event("m", "Teatro. “Una cosa”.", "2026-12-10", "2026-12-12", "Teatro Arriaga", hours)
        municipal["horas_dia"] = {"2026-12-10": ["18:00"]}
        other_day = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga", hour="18:00")
        self.assertIsNone(match_score(municipal, other_day))
        same_day = event("k", "Otra función distinta", "2026-12-10", place="Teatro Arriaga", hour="18:00")
        self.assertEqual(match_score(municipal, same_day)[1], "lugar, día y hora")

    def test_partial_kk_day_hours_do_not_use_other_days(self):
        municipal = event("m", "Teatro. “Una cosa”.", "2026-12-11", place="Teatro Arriaga", hour="18:00")
        kk = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga",
                   hour="Día 10, 18:00. Días 11 y 12, 20:00")
        kk["horas_dia"] = {"2026-12-10": ["18:00"]}
        self.assertIsNone(match_score(municipal, kk))

    def test_without_day_hours_hora_texto_is_used(self):
        municipal = event("m", "Teatro. “Una cosa”.", "2026-12-10", "2026-12-11", "Teatro Arriaga", "18:00 y 20:00")
        for day, hour in (("2026-12-10", "20:00"), ("2026-12-11", "18:00")):
            with self.subTest(day=day):
                kk = event("k", "Otra función distinta", day, place="Teatro Arriaga", hour=hour)
                self.assertEqual(match_score(municipal, kk)[1], "lugar, día y hora")
        kk = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga", hour="21:00")
        self.assertIsNone(match_score(municipal, kk))

    def test_kk_day_hours_are_used_when_present(self):
        municipal = event("m", "Teatro. “Una cosa”.", "2026-12-10", "2026-12-11", "Teatro Arriaga", "Día 10, 18:00. Día 11, 20:00")
        municipal["horas_dia"] = {"2026-12-10": ["18:00"], "2026-12-11": ["20:00"]}
        kk = event("k", "Otra función distinta", "2026-12-11", place="Teatro Arriaga", hour="Día 10, 20:00. Día 11, 18:00")
        kk["horas_dia"] = {"2026-12-10": ["20:00"], "2026-12-11": ["18:00"]}
        self.assertIsNone(match_score(municipal, kk))
        kk["horas_dia"]["2026-12-11"] = ["20:00"]
        self.assertEqual(match_score(municipal, kk)[1], "lugar, día y hora")

    def test_place_is_inferred_from_confirmed_partners(self):
        # El XML no trae lugar: «Rojo Nieve» solo empareja cuando «Compasión» confirma el Pabellón 6
        municipal = [event("m", "Teatro. “Compasión”. / Teatro. “Bajo nieve”.", "2026-12-10", "2026-12-12", hour="19:30")]
        kk = [event("k1", 'Ciclo: "COMPASIÓN"', "2026-12-10", place="Pabellón 6", hour="19:30"),
              event("k2", 'Ciclo: "Rojo Nieve"', "2026-12-11", place="Pabellón 6", hour="19:30"),
              event("k3", 'Ciclo: "Rojo Nieve"', "2026-12-11", place="Otro sitio", hour="19:30")]
        self.assertEqual([i for i, _ in match_sources(municipal, kk)["m"]], ["k1", "k2"])

    def test_each_kk_event_goes_to_its_best_municipal_event(self):
        municipal = [event("m1", "Kontzertua. Merino.", "2026-12-10", place="Cotton Club"),
                     event("m2", "Kontzertuak. Merino. / Otros.", "2026-12-01", "2026-12-31")]
        kk = [event("k", "Merino", "2026-12-10", place="Cotton Club")]
        self.assertEqual(match_sources(municipal, kk), {"m1": [("k", "título y lugar")]})


class KkEventTest(unittest.TestCase):
    def setUp(self):
        self.report = build_data.Report()

    def test_fields(self):
        item = kk_items("THALATHA")["THALATHA"]
        event_ = build_data.build_kk_event(item, self.report)
        self.assertEqual(event_["id"], "2026120215040547")
        self.assertEqual((event_["inicio"], event_["fin"], event_["permanente"]), ("2026-12-11", "2026-12-11", False))
        self.assertEqual(event_["lugar"]["es"], "JAZZON Aretoa")
        self.assertEqual(event_["hora_inicio"], "19:30")  # «19:30 + 20:30 + 21:30»
        self.assertEqual(event_["precio"]["es"], "10 / 12 €")
        self.assertIs(event_["gratuito"], False)
        self.assertEqual((event_["fuente"], event_["estado"], event_["ficha_url"]), ("kulturklik", None, None))
        # Las coordenadas del API son las del municipio: no se usan nunca
        self.assertIsNone(event_["coords"])
        self.assertIsNone(event_["direccion"])
        for url in event_["imagenes"]:
            self.assertTrue(url.startswith("https://opendata.euskadi.eus/"))

    def test_postponed(self):
        name = "(APLAZADO) Entradas Álex Fernández (10 de diciembre - Bilbao)"
        event_ = build_data.build_kk_event(kk_items(name)[name], self.report)
        self.assertEqual((event_["titulo"]["es"], event_["estado"]), ("Álex Fernández", "aplazado"))


class HoraTextEuTest(unittest.TestCase):
    """Horario en euskera de KulturKlik (SPECS §4.4 y §12, 19-12-2026)."""

    def build(self, es, eu):
        item = copy.deepcopy(kk_items("THALATHA")["THALATHA"])
        item["openingHoursEs"] = es
        item["openingHoursEu"] = eu
        return build_data.build_kk_event(item, build_data.Report())

    def test_translated(self):
        event_ = self.build("De lunes a viernes: 11:00-14:00 y 17:00-20:30",
                            "Astelehenetik ostiralera: 11:00-14:00 eta 17:00-20:30")
        self.assertEqual(event_["hora_texto"], "De lunes a viernes: 11:00-14:00 y 17:00-20:30")
        self.assertEqual(event_["hora_texto_eu"], "Astelehenetik ostiralera: 11:00-14:00 eta 17:00-20:30")
        self.assertEqual((event_["hora_inicio"], event_["hora_fin"]), ("11:00", "14:00"))

    def test_same_text_is_null(self):
        event_ = self.build("19:00", "19:00")
        self.assertEqual(event_["hora_texto"], "19:00")
        self.assertIsNone(event_["hora_texto_eu"])

    def test_only_eu_keeps_hora_texto_empty(self):
        event_ = self.build(None, "Astelehenetik ostiralera: 11:00-14:00")
        self.assertIsNone(event_["hora_texto"])
        self.assertEqual(event_["hora_texto_eu"], "Astelehenetik ostiralera: 11:00-14:00")
        self.assertIsNone(event_["hora_inicio"])
        self.assertIsNone(event_["hora_fin"])

    def test_merge_keeps_kk_eu_text(self):
        municipal = event("m", "Teatro. “Compasión”.", "2026-12-10", "2026-12-12", hour="19:30")
        municipal.update({"fuente": "ayuntamiento", "hora_texto_eu": None, "direccion": None,
                          "distrito": None, "ficha_url": None})
        kk = self.build("19:30", "19:30ean")
        kk["titulo"]["es"] = municipal["titulo"]["es"]
        kk["lugar"] = {"es": "Pabellón 6", "eu": "Pabellón 6"}
        kk["inicio"] = kk["fin"] = "2026-12-10"
        merged = build_data.merge_sources([municipal], [kk], build_data.Report())
        self.assertEqual(merged[0]["hora_texto_eu"], "19:30ean")
        self.assertEqual(merged[0]["hora_texto"], "19:30")  # se queda con el de KulturKlik


class FusionFixturesTest(unittest.TestCase):
    """Extremo a extremo: XML del 10-12 + KulturKlik, con --today 2026-12-10."""

    EXPECTED = {  # evento del XML (inicio del título) → ids de KulturKlik
        "Jazz kontzertua. Bilbaina Jazz Club": ["2026100610184344", "2026120215040547", "2026120215091313"],
        "Antzerkia / Teatro. “Compasión”": ["2026120112231294", "2026120112001407", "2026120112054066"],
        "Kontzertua. Álex Fernández": ["2026090113060294", "2026071411565189", "2026090810332059"],
        "Musikala. “The book of Mormon”": ["2026060914100450"],
        "EUSKAL MUSEOA. Ra Asensi": ["2026091109551661", "2026070807475216"],
        "Kontzertua. Hard GZ": ["2025122319500609"],
        "Kontzertua. Merino": ["2026012614120465"],
        "Kontzertua. Etzakit": ["2026042115105166"],
    }

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "agenda.json"
        code = run(*XML_ARGS, "--kulturklik", str(FIXTURES / "kulturklik"), "--out", str(cls.out),
                   "--offline", "--today", "2026-12-10", "--geocache", str(Path(cls.tmp.name) / "geocache.json"))
        assert code == 0, code
        cls.agenda = build_data.load_agenda(cls.out)
        cls.events = cls.agenda["eventos"]
        cls.by_id = {e["id"]: e for e in cls.events}
        cls.municipal = [e for e in cls.events if e["fuente"] == "ayuntamiento"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_schema_and_counts(self):
        self.assertEqual(build_data.validate_agenda(self.agenda), [])
        self.assertEqual(len(self.municipal), 17)  # 29 del XML − 12 emparejados
        self.assertEqual(len(self.events), 17 + 355)
        self.assertEqual([s["nombre"] for s in self.agenda["fuentes"]],
                         ["Kulturklik — Gobierno Vasco", "Ayuntamiento de Bilbao — Open Data"])

    def test_matched_municipal_events_are_replaced_by_kulturklik(self):
        titles = [e["titulo"]["es"] for e in self.municipal]
        for prefix, kk_ids in self.EXPECTED.items():
            with self.subTest(prefix=prefix):
                self.assertFalse(any(t.startswith(prefix) for t in titles))
                for kk_id in kk_ids:
                    ficha = self.by_id[kk_id]["ficha_url"]
                    self.assertTrue(ficha and ficha["es"].startswith("https://www.bilbao.eus/"), kk_id)

    def test_wrong_candidates_are_not_matched(self):
        titles = [e["titulo"]["es"] for e in self.municipal]
        # Otro coro, otro día / un taller distinto en ALEA
        self.assertTrue(any("Andre Berri" in t for t in titles))
        self.assertTrue(any("ALEA elkartea" in t for t in titles))
        self.assertIsNone(self.by_id["2026112610243428"]["ficha_url"])
        self.assertIsNone(self.by_id["2026093020541375"]["ficha_url"])

    def test_permanent_municipal_offer_is_kept(self):
        titles = " ".join(e["titulo"]["es"] for e in self.municipal)
        for name in ("Red de Caminantes", "Gabarra Athletic", "ERAIN", "Carola", "Funicular", "Scape Room"):
            self.assertIn(name, titles)

    def test_status_and_no_municipality_coords(self):
        self.assertEqual(self.by_id["2026090113060294"]["estado"], "aplazado")
        for e in self.events:
            self.assertNotEqual(e["coords"], MUNICIPALITY_COORDS, e["id"])

    def test_kulturklik_failure_publishes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            code = run(*XML_ARGS, "--kulturklik", str(Path(tmp) / "no-existe"), "--out", str(out), "--offline",
                       "--today", "2026-12-10", "--geocache", str(Path(tmp) / "geocache.json"))
            self.assertEqual(code, 1)
            self.assertFalse(out.exists())


class MunicipalFeedDownTest(unittest.TestCase):
    """Feed ES caído y KulturKlik bien: KulturKlik + eventos municipales de la publicación anterior."""

    KK = ("--kulturklik", str(FIXTURES / "kulturklik"))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "agenda.json"
        self.common = ("--out", str(self.out), "--offline", "--geocache", str(self.dir / "geocache.json"))
        self.down = ("--es", str(self.dir / "no-existe.xml"), "--eu", "", "--json", "", "--json-eu", "")

    def tearDown(self):
        self.tmp.cleanup()

    def publish_ok_on_10th(self) -> dict:
        self.assertEqual(run(*XML_ARGS, *self.KK, *self.common, "--today", "2026-12-10"), 0)
        return build_data.load_agenda(self.out)

    def test_reuses_saved_municipal_events_and_links(self):
        before = self.publish_ok_on_10th()
        self.assertEqual(before["fecha_ayuntamiento"], "2026-12-10")
        self.assertEqual(run(*self.down, *self.KK, *self.common, "--today", "2026-12-11"), 0)
        after = build_data.load_agenda(self.out)
        self.assertEqual(build_data.validate_agenda(after), [])
        self.assertEqual((after["fecha_feed"], after["fecha_ayuntamiento"]), ("2026-12-11", "2026-12-10"))
        kept = {e["id"] for e in after["eventos"] if e["fuente"] == "ayuntamiento"}
        expected = {e["id"] for e in before["eventos"] if e["fuente"] == "ayuntamiento" and e["fin"] >= "2026-12-11"}
        self.assertEqual(kept, expected)
        self.assertTrue(kept)
        self.assertLess(len(kept), 17)  # los del 10-12 ya no están
        # Los eventos de KulturKlik conservan la ficha municipal que les añadió el XML
        by_id = {e["id"]: e for e in after["eventos"]}
        enriched = [e for e in before["eventos"] if e["fuente"] == "kulturklik" and e["ficha_url"] and e["id"] in by_id]
        self.assertGreaterEqual(len(enriched), 5)
        for event in enriched:
            self.assertEqual(by_id[event["id"]]["ficha_url"], event["ficha_url"], event["id"])
            self.assertEqual(by_id[event["id"]]["lugar"], event["lugar"], event["id"])

    def test_old_saved_events_are_not_reused(self):
        self.publish_ok_on_10th()
        self.assertEqual(run(*self.down, *self.KK, *self.common, "--today", "2026-12-18"), 0)
        after = build_data.load_agenda(self.out)
        self.assertIsNone(after["fecha_ayuntamiento"])
        self.assertEqual({e["fuente"] for e in after["eventos"]}, {"kulturklik"})

    def test_without_previous_publication_only_kulturklik(self):
        self.assertEqual(run(*self.down, *self.KK, *self.common, "--today", "2026-12-11"), 0)
        after = build_data.load_agenda(self.out)
        self.assertIsNone(after["fecha_ayuntamiento"])
        self.assertEqual({e["fuente"] for e in after["eventos"]}, {"kulturklik"})

    def test_both_sources_down_publishes_nothing(self):
        self.publish_ok_on_10th()
        index = self.out.read_bytes()
        code = run(*self.down, "--kulturklik", str(self.dir / "no-existe"), *self.common, "--today", "2026-12-11")
        self.assertEqual(code, 1)
        self.assertEqual(self.out.read_bytes(), index)


if __name__ == "__main__":
    unittest.main()
