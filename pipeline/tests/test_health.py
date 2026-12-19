"""Comprobación de los datos publicados (pipeline/health.py), sin red."""

import contextlib
import io
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import health  # noqa: E402
from health import check  # noqa: E402
from sources import SourceError  # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")


def agenda(generado="2026-12-13T10:21:04+01:00", fecha_feed="2026-12-13", fecha_ayuntamiento="2026-12-13", eventos=3):
    return {"version": 2, "generado": generado, "fecha_feed": fecha_feed,
            "fecha_ayuntamiento": fecha_ayuntamiento, "eventos": [{"id": str(i)} for i in range(eventos)]}


def at(hour, minute, day=13, month=12):
    return datetime(2026, month, day, hour, minute, tzinfo=MADRID)


class CheckTest(unittest.TestCase):
    def test_morning_with_todays_data(self):
        self.assertEqual(check(agenda(), at(11, 15)), ([], []))

    def test_morning_with_yesterdays_data(self):
        errors, _ = check(agenda(generado="2026-12-12T13:31:00+01:00", fecha_feed="2026-12-12",
                                 fecha_ayuntamiento="2026-12-12"), at(11, 15))
        self.assertEqual(errors[0], "Los datos publicados son del 2026-12-12; hoy es 2026-12-13.")
        self.assertIn("se generó el 2026-12-12 a las 13:31", errors[1])

    def test_regenerated_less_than_6_hours_ago(self):
        self.assertEqual(check(agenda(generado="2026-12-13T09:21:00+01:00"), at(15, 15)), ([], []))
        self.assertEqual(check(agenda(generado="2026-12-13T09:15:00+01:00"), at(15, 15)), ([], []))

    def test_not_regenerated_for_more_than_6_hours(self):
        errors, _ = check(agenda(generado="2026-12-13T07:31:04+01:00"), at(15, 15))
        self.assertEqual(len(errors), 1)
        self.assertIn("se generó a las 07:31, hace más de 6 horas", errors[0])
        self.assertEqual(len(check(agenda(generado="2026-12-13T09:14:00+01:00"), at(15, 15))[0]), 1)

    def test_municipal_feed_down_is_only_a_warning(self):
        errors, warnings = check(agenda(fecha_ayuntamiento="2026-12-12"), at(11, 15))
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("2026-12-12", warnings[0])

    def test_no_municipal_data_at_all_is_only_a_warning(self):
        errors, warnings = check(agenda(fecha_ayuntamiento=None), at(11, 15))
        self.assertEqual((errors, len(warnings)), ([], 1))

    def test_without_events(self):
        errors, _ = check(agenda(eventos=0), at(11, 15))
        self.assertEqual(errors, ["La agenda publicada no tiene eventos."])
        data = agenda()
        del data["eventos"]
        self.assertEqual(len(check(data, at(11, 15))[0]), 1)

    def test_malformed_or_missing_fields(self):
        self.assertEqual(len(check(agenda(generado="ayer por la tarde"), at(11, 15))[0]), 1)
        self.assertEqual(len(check(agenda(generado="2026-12-13T07:31:04"), at(11, 15))[0]), 1)  # sin zona
        self.assertEqual(len(check(agenda(fecha_feed="13/12/2026"), at(11, 15))[0]), 1)
        data = agenda()
        del data["generado"], data["fecha_feed"]
        self.assertEqual(len(check(data, at(11, 15))[0]), 2)

    def test_summer_and_winter_offsets(self):
        summer = dict(fecha_feed="2026-07-15", fecha_ayuntamiento="2026-07-15")
        # Verano (+02:00): a las 16:17 en Madrid valen las 13:31 (+02:00), que en UTC son las 11:31Z
        self.assertEqual(check(agenda(generado="2026-07-15T13:31:00+02:00", **summer), at(16, 17, day=15, month=7)), ([], []))
        self.assertEqual(check(agenda(generado="2026-07-15T11:31:00+00:00", **summer), at(16, 17, day=15, month=7)), ([], []))
        # 11:31+01:00 son las 12:31 en Madrid: 3 h 46 min, dentro del margen de 6 horas
        self.assertEqual(check(agenda(generado="2026-07-15T11:31:00+01:00", **summer), at(16, 17, day=15, month=7)), ([], []))
        self.assertEqual(len(check(agenda(generado="2026-07-15T08:31:00+01:00", **summer), at(16, 17, day=15, month=7))[0]), 1)
        # Invierno (+01:00): 12:16 solo tiene 3 h 1 min a las 15:17; 09:16 supera las 6 horas
        self.assertEqual(check(agenda(generado="2026-12-13T12:16:00+01:00"), at(15, 17)), ([], []))
        self.assertEqual(len(check(agenda(generado="2026-12-13T09:16:00+01:00"), at(15, 17))[0]), 1)
        self.assertEqual(check(agenda(generado="2026-12-13T12:31:00+00:00"), at(15, 17)), ([], []))

    def test_now_in_another_zone_is_read_in_madrid(self):
        # 23:30 UTC del 12-12 son las 00:30 del 13-12 en Madrid
        utc_now = datetime(2026, 12, 12, 23, 30, tzinfo=ZoneInfo("UTC"))
        self.assertEqual(check(agenda(generado="2026-12-13T00:21:00+01:00"), utc_now)[0], [])


class MainTest(unittest.TestCase):
    def run_main(self, reader, argv=()):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.dict("os.environ", {}, clear=False) as env:
            env.pop("GITHUB_STEP_SUMMARY", None)
            code = health.main(list(argv), now=at(11, 17), reader=reader)
        return code, out.getvalue()

    def test_ok_reads_pages_once_with_a_fresh_parameter(self):
        urls = []

        def reader(url):
            urls.append(url)
            return json.dumps(agenda()).encode()

        code, out = self.run_main(reader)
        self.assertEqual(code, 0)
        self.assertEqual(len(urls), 1)
        self.assertRegex(urls[0], r"^https://agendabotxera\.eus/data/agenda\.json\?t=\d+$")
        self.assertNotIn("::error::", out)

    def test_errors_and_warnings_are_annotations(self):
        reader = lambda url: json.dumps(agenda(fecha_feed="2026-12-12", fecha_ayuntamiento="2026-12-12")).encode()  # noqa: E731
        code, out = self.run_main(reader)
        self.assertEqual(code, 1)
        self.assertIn("::error::Los datos publicados son del 2026-12-12; hoy es 2026-12-13.", out)
        self.assertIn("::warning::", out)

    def test_download_failure_is_an_error(self):
        def reader(url):
            raise SourceError(f"No se puede descargar {url}: HTTP Error 404: Not Found")

        code, out = self.run_main(reader, ["--url", "https://example.org/agenda.json"])
        self.assertEqual(code, 1)
        self.assertIn("::error::No se ha podido leer la web publicada (https://example.org/agenda.json)", out)

    def test_not_json_is_an_error(self):
        code, out = self.run_main(lambda url: b"<html>404</html>")
        self.assertEqual(code, 1)
        self.assertIn("::error::No se ha podido leer la web publicada", out)


if __name__ == "__main__":
    unittest.main()
