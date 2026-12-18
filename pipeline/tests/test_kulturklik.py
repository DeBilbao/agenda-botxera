"""Descarga de KulturKlik (SPECS §2.2): ventana de fechas, paginación y fixtures reales del 11-12-2026."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kulturklik  # noqa: E402
from kulturklik import (  # noqa: E402
    MAX_PAGES, directory_reader, event_dates, fetch_events, in_window, month_url,
    months_in_window, page_filename, parse_page,
)
import sources  # noqa: E402
from sources import USER_AGENT, SourceError  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "kulturklik"
TODAY = date(2026, 12, 11)


def page(items, total_pages=1, total_items=None):
    body = {"totalItems": len(items) if total_items is None else total_items,
            "totalPages": total_pages, "currentPage": 1, "items": items}
    return json.dumps(body).encode("utf-8")


def item(event_id, start, end=None):
    return {"id": event_id, "nameEs": event_id,
            "startDate": f"{start}T00:00:00Z", "endDate": f"{end or start}T00:00:00Z"}


class FakeApi:
    """Lector de páginas en memoria que cuenta las peticiones."""

    def __init__(self, pages):
        self.pages = pages  # (año, mes, página) → bytes
        self.calls = []

    def __call__(self, year, month, page_number):
        self.calls.append((year, month, page_number))
        try:
            return self.pages[(year, month, page_number)]
        except KeyError:
            raise SourceError(f"404 {year}-{month} p{page_number}") from None


class WindowTest(unittest.TestCase):
    def test_months_in_window(self):
        self.assertEqual(months_in_window(date(2026, 12, 11)), [(2026, 12), (2027, 1)])
        self.assertEqual(months_in_window(date(2026, 12, 1)), [(2026, 12)])  # 1 + 30 = 31 de diciembre
        self.assertEqual(months_in_window(date(2027, 1, 31)), [(2027, 1), (2027, 2), (2027, 3)])

    def test_dates_are_read_as_local_without_timezone_shift(self):
        # Medianoche UTC del 12: convertir a otra zona podría cambiar el día. Se toma tal cual.
        self.assertEqual(event_dates(item("a", "2026-12-12")), ("2026-12-12", "2026-12-12"))
        self.assertEqual(event_dates({"startDate": "2026-12-12T00:00:00Z"}), ("2026-12-12", "2026-12-12"))
        self.assertEqual(event_dates({"startDate": "2026-12-12T00:00:00Z", "endDate": "2026-12-01T00:00:00Z"}),
                         ("2026-12-12", "2026-12-12"))  # fin anterior al inicio: se corrige
        self.assertIsNone(event_dates({"startDate": ""}))
        self.assertIsNone(event_dates({"startDate": "2026-13-45T00:00:00Z"}))
        self.assertIsNone(event_dates({}))

    def test_in_window_limits(self):
        self.assertTrue(in_window(("2026-12-11", "2026-12-11"), TODAY))   # hoy
        self.assertTrue(in_window(("2026-12-01", "2026-12-11"), TODAY))   # acaba hoy
        self.assertTrue(in_window(("2027-01-10", "2027-01-10"), TODAY))   # hoy + 30
        self.assertFalse(in_window(("2027-01-11", "2027-01-11"), TODAY))  # hoy + 31
        self.assertFalse(in_window(("2026-12-10", "2026-12-10"), TODAY))  # ayer

    def test_url_and_filename(self):
        self.assertEqual(month_url(2027, 1, 2),
                         "https://api.euskadi.eus/culture/events/v1.0/events/byMonth/2027/01/byMunicipality/48/167?_elements=100&_page=2")
        self.assertEqual(page_filename(2027, 1, 2), "kulturklik-2027-01-p2.json")


class ParsePageTest(unittest.TestCase):
    def test_valid_page(self):
        items, pages, total = parse_page(page([item("a", "2026-12-11")], total_pages=3, total_items=250))
        self.assertEqual((len(items), pages, total), (1, 3, 250))

    def test_control_characters_inside_strings_are_tolerated(self):
        raw = b'{"totalItems":1,"totalPages":1,"items":[{"id":"a","nameEs":"uno\tdos\nl\xc3\xadnea"}]}'
        items, _, _ = parse_page(raw)
        self.assertEqual(items[0]["nameEs"], "uno\tdos\nlínea")

    def test_invalid_responses_raise(self):
        for raw in (b"<html>503</html>", b"[]", b'{"items": "nada"}', b'{"items": [], "totalPages": "x"}'):
            with self.subTest(raw=raw), self.assertRaises(SourceError):
                parse_page(raw)


class FetchTest(unittest.TestCase):
    def test_paginates_every_month_once_and_deduplicates(self):
        api = FakeApi({
            (2026, 12, 1): page([item("a", "2026-12-11"), item("b", "2026-12-20", "2027-01-05")], total_pages=2, total_items=3),
            (2026, 12, 2): page([item("c", "2026-12-05")], total_pages=2, total_items=3),  # ya terminado
            (2027, 1, 1): page([item("b", "2026-12-20", "2027-01-05"), item("d", "2027-01-20")]),  # d: fuera
        })
        result = fetch_events(TODAY, api)
        self.assertEqual(api.calls, [(2026, 12, 1), (2026, 12, 2), (2027, 1, 1)])
        self.assertEqual([e["id"] for e in result.events], ["a", "b"])
        self.assertEqual(result.stats, {"descargados": 5, "duplicados": 1, "no_validos": 0,
                                        "fuera_de_ventana": 2, "paginas": 3, "publicables": 2})
        self.assertEqual(set(result.pages), {"kulturklik-2026-12-p1.json", "kulturklik-2026-12-p2.json",
                                             "kulturklik-2027-01-p1.json"})
        self.assertEqual(result.warnings, [])

    def test_items_without_id_or_date_are_counted_and_skipped(self):
        api = FakeApi({
            (2026, 12, 1): page([item("a", "2026-12-11"), {"id": "x"}, {"startDate": "2026-12-11T00:00:00Z"}]),
            (2027, 1, 1): page([]),
        })
        result = fetch_events(TODAY, api)
        self.assertEqual([e["id"] for e in result.events], ["a"])
        self.assertEqual(result.stats["no_validos"], 2)

    def test_non_object_items_are_counted_and_skipped(self):
        api = FakeApi({
            (2026, 12, 1): page([None, 7, "evento", item("a", "2026-12-11")]),
            (2027, 1, 1): page([]),
        })
        result = fetch_events(TODAY, api)
        self.assertEqual([e["id"] for e in result.events], ["a"])
        self.assertEqual(result.stats["descargados"], 4)
        self.assertEqual(result.stats["no_validos"], 3)
        self.assertEqual(result.stats["publicables"], 1)

    def test_unsafe_ids_are_counted_and_skipped(self):
        api = FakeApi({
            (2026, 12, 1): page([item("../fuera", "2026-12-11"), item("a" * 65, "2026-12-11"),
                                 item("valido_1", "2026-12-11")]),
            (2027, 1, 1): page([]),
        })
        result = fetch_events(TODAY, api)
        self.assertEqual([e["id"] for e in result.events], ["valido_1"])
        self.assertEqual(result.stats["descargados"], 3)
        self.assertEqual(result.stats["no_validos"], 2)
        self.assertEqual(result.stats["publicables"], 1)

    def test_integer_id_is_accepted_as_text_but_bool_is_rejected(self):
        numeric = {**item("123", "2026-12-11"), "id": 123}
        boolean = {**item("true", "2026-12-11"), "id": True}
        api = FakeApi({(2026, 12, 1): page([numeric, boolean]), (2027, 1, 1): page([])})
        result = fetch_events(TODAY, api)
        self.assertEqual([e["id"] for e in result.events], ["123"])
        self.assertEqual(result.stats["no_validos"], 1)
        self.assertEqual(result.stats["publicables"], 1)

    def test_announced_total_mismatch_is_a_warning(self):
        api = FakeApi({(2026, 12, 1): page([item("a", "2026-12-11")], total_items=2), (2027, 1, 1): page([])})
        self.assertEqual(len(fetch_events(TODAY, api).warnings), 1)

    def test_network_failure_aborts_everything(self):
        # Falta la página 2: no se devuelve una agenda a medias.
        api = FakeApi({(2026, 12, 1): page([item("a", "2026-12-11")], total_pages=2)})
        with self.assertRaises(SourceError):
            fetch_events(TODAY, api)

    def test_absurd_page_count_is_rejected(self):
        api = FakeApi({(2026, 12, 1): page([], total_pages=MAX_PAGES + 1)})
        with self.assertRaises(SourceError):
            fetch_events(TODAY, api)
        self.assertEqual(len(api.calls), 1)


class RealFixturesTest(unittest.TestCase):
    """Páginas reales descargadas el 11-12-2026 (diciembre: 5 páginas, enero: 2)."""

    @classmethod
    def setUpClass(cls):
        cls.result = fetch_events(TODAY, directory_reader(FIXTURES))
        cls.by_name = {e["nameEs"]: e for e in cls.result.events}

    def test_stats(self):
        self.assertEqual(self.result.stats, {"descargados": 603, "duplicados": 68, "no_validos": 0,
                                             "fuera_de_ventana": 190, "paginas": 7, "publicables": 345})
        self.assertEqual(self.result.warnings, [])

    def test_unique_and_inside_window(self):
        ids = [e["id"] for e in self.result.events]
        self.assertEqual(len(ids), len(set(ids)))
        for event in self.result.events:
            self.assertTrue(in_window(event_dates(event), TODAY), event["id"])

    def test_pages_are_kept_byte_for_byte(self):
        for name, raw in self.result.pages.items():
            self.assertEqual(raw, (FIXTURES / name).read_bytes(), name)

    def test_known_events(self):
        self.assertEqual(event_dates(self.by_name["THALATHA"]), ("2026-12-11", "2026-12-11"))
        self.assertIn('Ciclo Emergentes 2026: "Rojo Nieve"', self.by_name)
        self.assertEqual(event_dates(self.by_name['"The book of Mormon"']), ("2026-12-03", "2026-12-30"))
        # Un evento que empezó en octubre y sigue activo hoy entra en la ventana
        names = [e["nameEs"] for e in self.result.events]
        self.assertTrue(any("Uhinak" in n for n in names))

    def test_past_postponed_event_is_outside_window(self):
        # «(APLAZADO) Entradas Álex Fernández» era del día 10: no se publica el 11
        self.assertFalse(any("Álex Fernández" in e["nameEs"] for e in self.result.events))


class CliTest(unittest.TestCase):
    def test_saves_pages_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(kulturklik, "api_reader", lambda: directory_reader(FIXTURES)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kulturklik.main(["--out-dir", tmp, "--today", "2026-12-11"]), 0)
            saved = sorted(p.name for p in Path(tmp).iterdir())
            self.assertEqual(saved, sorted(p.name for p in FIXTURES.iterdir()))
            for name in saved:
                self.assertEqual((Path(tmp) / name).read_bytes(), (FIXTURES / name).read_bytes())

    def test_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(kulturklik, "api_reader", lambda: FakeApi({})), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(kulturklik.main(["--out-dir", tmp, "--today", "2026-12-11"]), 1)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class UserAgentTest(unittest.TestCase):
    """Sin red: se captura la petición que llegaría a urlopen."""

    def capture(self, call):
        requests = []

        def fake_urlopen(request, timeout=None):
            requests.append(request)
            return FakeResponse(page([]))

        with mock.patch.object(sources.urllib.request, "urlopen", fake_urlopen):
            call()
        self.assertEqual(len(requests), 1)
        return requests[0]

    def test_kulturklik_goes_without_our_user_agent(self):
        request = self.capture(lambda: kulturklik.api_reader()(2026, 12, 1))
        self.assertEqual(request.full_url, month_url(2026, 12, 1))
        self.assertIsNone(request.get_header("User-agent"))

    def test_other_sources_send_our_user_agent(self):
        request = self.capture(lambda: sources.read_source("https://www.bilbao.eus/agenda.xml"))
        self.assertEqual(request.get_header("User-agent"), USER_AGENT)


if __name__ == "__main__":
    unittest.main()
