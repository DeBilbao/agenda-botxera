"""El tiempo en Bilbao (pipeline/tiempo.py): normalización con respuestas reales del 16-12-2026,
día de emisión de ayer, cielo desconocido, respaldo y que no se filtra la clave (SPECS §2.5, §4.4)."""

import io
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import euskalmet  # noqa: E402
import tiempo  # noqa: E402
import rfc7515_clave as rfc  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "euskalmet"
FINGERPRINT = "f1e2d3c4b5a69788"


class Run:
    def __init__(self, test, *args, env=None, fallback=lambda url: None, responses=FIXTURES):
        self.dir = Path(tempfile.mkdtemp())
        test.addCleanup(shutil.rmtree, self.dir)
        self.out = self.dir / "tiempo.json"
        self.stream = io.StringIO()
        argv = ["--out", str(self.out), *args]
        if responses is not None:
            argv += ["--respuestas", str(responses)]
        self.code = tiempo.main(argv, env=env or {}, log=tiempo.Log(self.stream), fallback=fallback)
        self.log = self.stream.getvalue()
        self.data = json.loads(self.out.read_text()) if self.out.exists() else None


class NormalizeTest(unittest.TestCase):
    def test_real_responses(self):
        run = Run(self, "--ahora", "2026-12-16T13:20")
        self.assertEqual(run.code, 0)
        data = run.data
        self.assertEqual(data["generado"], "2026-12-16T13:20:00+01:00")
        self.assertEqual(data["emitido"], "2026-12-16T11:21:46+01:00")
        self.assertEqual(data["ahora"], {
            "origen": "prevision", "temperatura": 15.2, "cielo": "despejado", "noche": False,
            "hora": "2026-12-16T13:00:00+01:00", "viento_kmh": 26, "viento_dir": "SW"})
        hours = data["horas"]
        self.assertEqual(len(hours), 48)
        self.assertEqual([h["hora"] for h in hours], sorted(h["hora"] for h in hours))
        self.assertEqual(hours[0]["hora"], "2026-12-16T00:00:00+01:00")
        self.assertTrue(hours[0]["noche"])
        self.assertEqual(hours[19], {"hora": "2026-12-16T19:00:00+01:00", "temperatura": 11.9,
                                     "cielo": "chubascos", "noche": True, "lluvia_mm": 1.0,
                                     "viento_kmh": 17, "viento_dir": "SW"})
        days = data["dias"]
        self.assertEqual([d["fecha"] for d in days], [f"2026-12-{n}" for n in range(16, 23)])
        self.assertEqual(days[0]["min"], 9.5)
        self.assertEqual(days[0]["max"], 15.2)
        self.assertEqual(set(days[0]["texto"]), {"es", "eu"})
        self.assertTrue(days[0]["texto"]["eu"].startswith("Zerua hodei gutxirekin"))
        self.assertEqual(["texto" in d for d in days], [True] * 3 + [False] * 4)
        self.assertNotIn("desconocido", json.dumps(data))
        self.assertIn("6 peticiones", run.log)

    def test_morning_asks_only_today(self):
        run = Run(self, "--ahora", "2026-12-16T09:05")
        self.assertEqual(len(run.data["horas"]), 24)
        self.assertEqual(run.data["ahora"]["hora"], "2026-12-16T09:00:00+01:00")
        self.assertIn("5 peticiones", run.log)

    def test_issued_yesterday(self):
        # A la 1:00 del 17 aún no hay previsión emitida el 17: vale la del 16.
        run = Run(self, "--ahora", "2026-12-17T01:10")
        self.assertEqual(run.code, 0)
        self.assertEqual([d["fecha"] for d in run.data["dias"]], ["2026-12-17", "2026-12-18"])
        self.assertEqual(run.data["ahora"]["hora"], "2026-12-17T01:00:00+01:00")
        self.assertTrue(run.data["ahora"]["noche"])
        self.assertEqual(len(run.data["horas"]), 24)

    def test_midnight_pass_uses_yesterday_and_brings_today(self):
        # La pasada de las 0:20 del 17: aún no hay emisión del 17; usa la del 16 y trae hoy.
        run = Run(self, "--ahora", "2026-12-17T00:20")
        self.assertEqual(run.code, 0)
        self.assertEqual(run.data["emitido"], "2026-12-16T11:21:46+01:00")
        self.assertEqual(run.data["ahora"]["hora"], "2026-12-17T00:00:00+01:00")
        self.assertEqual(len(run.data["horas"]), 24)
        self.assertEqual(run.data["horas"][0]["hora"], "2026-12-17T00:00:00+01:00")
        self.assertEqual(run.data["horas"][-1]["hora"], "2026-12-17T23:00:00+01:00")
        self.assertTrue(run.data["ahora"]["noche"])
        self.assertEqual(run.data["dias"][0]["fecha"], "2026-12-17")
        self.assertIn("es", run.data["dias"][0]["texto"])
        self.assertIn("6 peticiones", run.log)

    def test_unknown_sky(self):
        log = tiempo.Log(io.StringIO())
        self.assertEqual(tiempo.sky({"id": "99", "nameByLang": {"SPANISH": "Calima"}}, log), "desconocido")
        self.assertIn("cielo desconocido de Euskalmet: «Calima» (símbolo 99)", log.stream.getvalue())
        for name, value in [("Chubascos de nieve", "nieve"), ("Tormenta con granizo", "tormenta"),
                            ("Muy nuboso", "cubierto"), ("Poco nuboso", "poco_nuboso"),
                            ("Intervalos nubosos", "nuboso"), ("Niebla", "niebla"),
                            ("Llovizna", "llovizna"), ("Lluvia fuerte", "lluvia")]:
            self.assertEqual(tiempo.sky({"nameByLang": {"SPANISH": name}}, log), value)

    def test_malformed_hours_are_skipped_and_valid_one_is_kept(self):
        day = datetime(2026, 12, 16).date()
        valid = {"range": "LocalTime:[13:00:00:000..13:59:59:999]", "temperature": {"value": 15.2},
                 "symbolSet": "malo", "windspeed": "malo", "winddirection": "malo"}
        log = tiempo.Log(io.StringIO())
        hours = tiempo.parse_hours([(day, {"trends": {"set": [None, 7, "hora", valid]}})], log)
        self.assertEqual(len(hours), 1)
        self.assertEqual(hours[0]["temperatura"], 15.2)
        self.assertEqual(hours[0]["cielo"], "desconocido")
        self.assertNotIn("viento_kmh", hours[0])
        self.assertNotIn("viento_dir", hours[0])

    def test_invalid_hour_is_skipped_with_warning(self):
        day = datetime(2026, 12, 16).date()
        invalid = {"range": "LocalTime:[99:00:00:000..99:59:59:999]", "temperature": {"value": 20}}
        valid = {"range": "LocalTime:[13:00:00:000..13:59:59:999]", "temperature": {"value": 15.2},
                 "symbolSet": {"weather": {"nameByLang": {"SPANISH": "Despejado"}}}}
        log = tiempo.Log(io.StringIO())
        hours = tiempo.parse_hours([(day, {"trends": {"set": [invalid, valid]}})], log)
        self.assertEqual(len(hours), 1)
        self.assertEqual(hours[0]["hora"], "2026-12-16T13:00:00+01:00")
        self.assertIn("hora 99 fuera de rango", log.stream.getvalue())

    def test_invalid_numbers_are_skipped_with_warnings(self):
        day = datetime(2026, 12, 16).date()
        huge = {"range": "LocalTime:[13:00:00:000..13:59:59:999]",
                "temperature": {"value": 10 ** 1000}}
        valid = {"range": "LocalTime:[14:00:00:000..14:59:59:999]", "temperature": {"value": 15.2},
                 "precipitation": {"value": float("nan")},
                 "windspeed": {"value": sys.float_info.max, "unit": "METERS_PER_SECOND"},
                 "symbolSet": {"weather": {"nameByLang": {"SPANISH": "Despejado"}}}}
        log = tiempo.Log(io.StringIO())
        hours = tiempo.parse_hours([(day, {"trends": {"set": [huge, valid]}})], log)
        self.assertEqual(len(hours), 1)
        self.assertNotIn("lluvia_mm", hours[0])
        self.assertNotIn("viento_kmh", hours[0])
        messages = log.stream.getvalue()
        self.assertIn("temperatura fuera de rango", messages)
        self.assertIn("precipitación fuera de rango", messages)
        self.assertIn("viento fuera de rango al convertirlo a km/h", messages)

    def test_extreme_dates_are_skipped_with_warnings(self):
        day = datetime(2026, 12, 16).date()
        extreme = "0001-01-01T00:00:00+14:00"
        valid = {"date": "2026-12-16T12:00:00Z", "temperatureRange": {"min": 9.5, "max": 15.2}}
        log = tiempo.Log(io.StringIO())
        trends = {"trendsByDate": {"set": [
            {"date": extreme, "temperatureRange": {"min": 1, "max": 2}}, valid,
        ]}}
        days = tiempo.parse_days(trends, [{"for": extreme, "temperatureRange": {"min": 1, "max": 2}}], day, log)
        self.assertEqual([item["fecha"] for item in days], ["2026-12-16"])
        messages = log.stream.getvalue()
        self.assertIn("fecha del día no válida", messages)
        self.assertIn("fecha de la previsión diaria no válida", messages)

    def test_malformed_days_are_skipped_and_valid_one_is_kept(self):
        day = datetime(2026, 12, 16).date()
        valid = {"date": "2026-12-16T12:00:00Z", "temperatureRange": {"min": 9.5, "max": 15.2},
                 "weather": {"nameByLang": "malo"}}
        log = tiempo.Log(io.StringIO())
        days = tiempo.parse_days({"trendsByDate": {"set": [None, 7, "día", valid]}},
                                 [None, 7, "diaria"], day, log)
        self.assertEqual(len(days), 1)
        self.assertEqual(days[0]["fecha"], "2026-12-16")
        self.assertEqual((days[0]["min"], days[0]["max"]), (9.5, 15.2))
        self.assertEqual(days[0]["cielo"], "desconocido")

    def test_wrong_forecast_containers_are_absent(self):
        day = datetime(2026, 12, 16).date()
        log = tiempo.Log(io.StringIO())
        for trends in (None, 7, "malo", []):
            with self.subTest(trends=trends):
                self.assertEqual(tiempo.parse_hours([(day, {"trends": trends})], log), [])
                self.assertEqual(tiempo.parse_days({"trendsByDate": trends}, [], day, log), [])
        for items in (None, 7, "malo", {}):
            with self.subTest(items=items):
                self.assertEqual(tiempo.parse_hours([(day, {"trends": {"set": items}})], log), [])
                self.assertEqual(tiempo.parse_days({"trendsByDate": {"set": items}}, [], day, log), [])

    def test_every_sky_has_texts_and_icon(self):
        site = Path(__file__).resolve().parents[2] / "site"
        es = json.loads((site / "i18n" / "es.json").read_text())
        eu = json.loads((site / "i18n" / "eu.json").read_text())
        sprite = (site / "icons" / "sprite.svg").read_text()
        for value in tiempo.SKIES:
            self.assertIn(f"weather.sky.{value}", es)
            self.assertIn(f"weather.sky.{value}", eu)
            self.assertIn(f'id="sky-{value}"', sprite)
        for value in tiempo.NIGHT_SKIES:
            self.assertIn(f'id="sky-{value}-noche"', sprite)
        for value in tiempo.WIND_POINTS.values():
            self.assertIn(f"weather.wind.{value}", es)
            self.assertIn(f"weather.wind.{value}", eu)

    def test_night_in_bilbao(self):
        madrid = tiempo.MADRID
        rise, set_ = tiempo.sun_times(datetime(2026, 12, 16).date())
        self.assertEqual((rise.hour, set_.hour), (8, 17))  # 8:4x y 17:3x en diciembre
        self.assertFalse(tiempo.is_night(datetime(2026, 6, 21, 21, 30, tzinfo=madrid)))
        self.assertTrue(tiempo.is_night(datetime(2026, 6, 21, 22, 30, tzinfo=madrid)))


class WebTiempoTest(unittest.TestCase):
    """El tiempo de madrugada y a primera hora: contenido, tope de 24 h, cron y recarga (SPECS §12, 17-12-2026)."""

    ROOT = Path(__file__).resolve().parents[2]

    def read(self, name: str) -> str:
        return (self.ROOT / name).read_text(encoding="utf-8")

    def test_contenido_y_tope_de_24_horas(self) -> None:
        js = self.read("site/js/tiempo.js")
        self.assertIn("const MAX_AGE_HOURS = 24;", js)
        self.assertIn("const MAX_AGE_MIN = MAX_AGE_HOURS * 60;", js)
        self.assertNotIn("6 * 60", js)
        usable = js[js.index("export function usableWeather("):]
        usable = usable[: usable.index("\n}\n")]
        self.assertIn("if (!current && !hoy) return null;", usable)
        self.assertIn("const hoy = dias.find", usable)
        self.assertNotIn("if (!ahora && !horas.length && !dias.length)", usable)
        self.assertNotIn("else if (data.ahora &&", usable)
        self.assertIn("weather.chipMax", js)
        self.assertIn("weather.updatedYesterday", js)
        self.assertIn("weather.updatedOn", js)

    def test_recarga_al_volver_a_la_pestana(self) -> None:
        app = self.read("site/js/app.js")
        self.assertIn("const WEATHER_RELOAD_MS = 30 * 60 * 1000;", app)
        start = app[app.index("async function startWeather("):]
        start = start[: start.index("\n}\n")]
        self.assertIn("const loaded = await loadWeather();", start)
        self.assertIn("if (loaded) {", start)
        self.assertIn("weather = loaded;", start)
        self.assertIn("weatherAt = Date.now();", start)
        self.assertIn("weatherLoaded = true;", start)
        # Si falla la recarga, no se sustituye el dato anterior ni se actualiza weatherAt.
        self.assertNotIn("weather = await loadWeather()", start)
        listener = app[app.index("document.addEventListener('visibilitychange'"):]
        listener = listener[: listener.index("\n  });\n")]
        self.assertIn("document.visibilityState !== 'visible'", listener)
        self.assertIn("Date.now() - weatherAt > WEATHER_RELOAD_MS", listener)
        self.assertIn("startWeather()", listener)
        self.assertNotIn("setInterval", app)

    def test_cron_cada_hora_todo_el_dia(self) -> None:
        workflow = self.read(".github/workflows/update.yml")
        self.assertIn('- cron: "20 * * * *"', workflow)
        self.assertNotIn("20 6-22", workflow)

    def test_claves_nuevas_en_los_cuatro_idiomas(self) -> None:
        for lang in ("es", "eu", "en", "fr"):
            strings = json.loads(self.read(f"site/i18n/{lang}.json"))
            for key in ("weather.chipMax", "weather.updatedYesterday", "weather.updatedOn"):
                self.assertIn(key, strings, lang)
        eu = json.loads(self.read("site/i18n/eu.json"))
        en = json.loads(self.read("site/i18n/en.json"))
        fr = json.loads(self.read("site/i18n/fr.json"))
        for key in ("weather.chipMax", "weather.updatedYesterday", "weather.updatedOn"):
            for strings in (eu, en, fr):
                self.assertIs(strings[key].get("_revisar"), True, key)
        es = json.loads(self.read("site/i18n/es.json"))
        self.assertIn("Máxima de hoy:", es["weather.chipMax"])
        self.assertIn("Actualizado ayer", es["weather.updatedYesterday"])


class FallbackTest(unittest.TestCase):
    def test_keeps_the_published_one(self):
        published = b'{"generado": "2026-12-16T12:20:00+01:00", "horas": [], "dias": []}\n'
        run = Run(self, responses=Path("/no/existe"), fallback=lambda url: published)
        self.assertEqual(run.code, 0)
        self.assertEqual(run.out.read_bytes(), published)
        self.assertIn("se mantiene el tiempo publicado", run.log)

    def test_nothing_published_writes_nothing(self):
        run = Run(self, responses=Path("/no/existe"))
        self.assertEqual(run.code, 0)
        self.assertFalse(run.out.exists())
        self.assertIn("la web no enseñará el tiempo", run.log)

    def test_missing_or_bad_key_does_not_fail(self):
        for env in ({}, {"EUSKALMET_CLAVE_PRIVADA": "no es una clave", "EUSKALMET_HUELLA": "x"}):
            run = Run(self, responses=None, env=env)
            self.assertEqual(run.code, 0)
            self.assertIn("se mantiene el tiempo publicado", run.log)

    def test_github_annotations(self):
        with mock.patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}):
            log = tiempo.Log(io.StringIO())
        log.warn("hola")
        self.assertEqual(log.stream.getvalue(), "::warning::hola\n")

    def test_malformed_responses_keep_the_published_one(self):
        published = b'{"generado": "2026-12-16T12:20:00+01:00", "horas": [], "dias": []}\n'
        with tempfile.TemporaryDirectory() as tmp:
            responses = Path(tmp)
            for source in FIXTURES.glob("*.json"):
                if "_measures_" in source.name:
                    data = {"trends": {"set": [None, 7, "hora"]}}
                elif "_trends_" in source.name:
                    data = {"trendsByDate": {"set": [None, 7, "día"]}}
                else:
                    data = {}
                (responses / source.name).write_text(json.dumps(data), encoding="utf-8")
            run = Run(self, "--ahora", "2026-12-16T13:20", responses=responses,
                      fallback=lambda url: published)
        self.assertEqual(run.code, 0)
        self.assertEqual(run.out.read_bytes(), published)
        self.assertIn("ninguna previsión reconocible", run.log)
        self.assertIn("se mantiene el tiempo publicado", run.log)

    def test_invalid_hour_data_uses_previous_or_writes_nothing(self):
        published = b'{"generado": "2026-12-16T12:20:00+01:00", "horas": [], "dias": []}\n'
        with tempfile.TemporaryDirectory() as tmp:
            responses = Path(tmp) / "responses"
            responses.mkdir()
            for source in FIXTURES.glob("*.json"):
                if "_measures_" in source.name:
                    data = {"trends": {"set": [{
                        "range": "LocalTime:[99:00:00:000..99:59:59:999]",
                        "temperature": {"value": 15.2},
                    }]}}
                elif "_trends_" in source.name:
                    data = {"trendsByDate": {"set": []}}
                else:
                    data = {}
                (responses / source.name).write_text(json.dumps(data), encoding="utf-8")
            previous_url = "https://example.test/tiempo.json"
            fallback = mock.Mock(return_value=published)
            run = Run(self, "--ahora", "2026-12-16T13:20", "--anterior", previous_url,
                      responses=responses, fallback=fallback)
            self.assertEqual(run.code, 0)
            self.assertEqual(run.out.read_bytes(), published)
            self.assertIn("hora 99 fuera de rango", run.log)
            self.assertIn("se mantiene el tiempo publicado", run.log)
            fallback.assert_called_once_with(previous_url)

            without = Run(self, "--ahora", "2026-12-16T13:20", "--anterior", previous_url,
                          responses=responses, fallback=lambda url: None)
            self.assertEqual(without.code, 0)
            self.assertFalse(without.out.exists())
            self.assertIn("hora 99 fuera de rango", without.log)
            self.assertIn("la web no enseñará el tiempo", without.log)

    def test_programming_errors_do_fail(self):
        with mock.patch.object(tiempo, "build", side_effect=KeyError("x")), self.assertRaises(KeyError):
            Run(self, "--ahora", "2026-12-16T13:20")


class SecretsTest(unittest.TestCase):
    def test_key_and_fingerprint_never_leave(self):
        tokens = []

        def fetcher(token, **kwargs):
            tokens.append(token)
            return euskalmet.directory_fetcher(FIXTURES)

        env = {"EUSKALMET_CLAVE_PRIVADA": rfc.PKCS8_PEM, "EUSKALMET_HUELLA": FINGERPRINT + "\n"}
        with mock.patch.object(euskalmet, "http_fetcher", fetcher):
            run = Run(self, "--ahora", "2026-12-16T13:20", responses=None, env=env)
        self.assertEqual(len(tokens), 1)
        self.assertIn(".", tokens[0])
        written = run.out.read_text() + run.log
        body = "".join(rfc.PKCS8_PEM.splitlines()[1:-1])
        for secret in (FINGERPRINT, tokens[0], tokens[0].split(".")[1], body[:24], body[-24:], str(rfc.D)[:20]):
            self.assertNotIn(secret, written)

    def test_key_from_files(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        (folder / "k.txt").write_text(rfc.PKCS1_PEM)
        (folder / "h.txt").write_text(FINGERPRINT)
        env = {"EUSKALMET_CLAVE_FICHERO": str(folder / "k.txt"), "EUSKALMET_HUELLA_FICHERO": str(folder / "h.txt")}
        token = tiempo.token_from_env(env, datetime(2026, 12, 16, tzinfo=tiempo.MADRID))
        self.assertEqual(token.count("."), 2)


if __name__ == "__main__":
    unittest.main()
