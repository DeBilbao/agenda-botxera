"""La agenda desde GitHub Actions (SPECS §4.6, §12 19-12-2026): ficheros municipales en bruto
que sube el Mac (data/ayuntamiento/), su caducidad a los 7 días y el respaldo con la agenda
publicada cuando no se puede generar. Sin red."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import build_data  # noqa: E402
import descargar_ayuntamiento  # noqa: E402
from _support import without_step_summary  # noqa: E402
from sources import DOWNLOAD_INFO, MUNICIPAL_FILES, SourceError  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_SOURCES = {
    "es": str(FIXTURES / "AgendaMunicipal.xml"),
    "eu": str(FIXTURES / "AgendaMunicipal_eu.xml"),
    "json": str(FIXTURES / "EventosInfoBilbao.json"),
    "json_eu": str(FIXTURES / "EventosInfoBilbao_eu.json"),
}
KK = ("--kulturklik", str(FIXTURES / "kulturklik"))
MADRID = ZoneInfo("Europe/Madrid")


def morning(day: int) -> datetime:
    return datetime(2026, 12, day, 7, 31, 5, tzinfo=MADRID)


def quiet(fn, *args, **kwargs):
    with without_step_summary(), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as out:
        code = fn(*args, **kwargs)
    return code, out.getvalue()


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "ayuntamiento"

    def tearDown(self):
        self.tmp.cleanup()

    def download(self, sources=FIXTURE_SOURCES, day=10) -> list[str]:
        return descargar_ayuntamiento.download(self.folder, sources, morning(day))

    def test_writes_the_four_files_byte_for_byte_and_the_moment(self):
        self.assertEqual(self.download(), [])
        for key, name in MUNICIPAL_FILES.items():
            self.assertEqual((self.folder / name).read_bytes(), Path(FIXTURE_SOURCES[key]).read_bytes(), name)
        info = json.loads((self.folder / DOWNLOAD_INFO).read_text(encoding="utf-8"))
        self.assertEqual(info["descargado"], "2026-12-10T07:31:05+01:00")
        self.assertGreater(info["eventos_es"], 0)

    def test_broken_or_empty_es_feed_touches_nothing(self):
        self.download()
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        empty = Path(self.tmp.name) / "vacio.xml"
        empty.write_text("<?xml version='1.0'?><eventos></eventos>", encoding="utf-8")
        for broken in (str(empty), str(Path(self.tmp.name) / "no-existe.xml")):
            with self.assertRaises(SourceError):
                self.download({**FIXTURE_SOURCES, "es": broken}, day=11)
            self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, before)

    def test_cli_exits_1_without_es_feed(self):
        code, _ = quiet(descargar_ayuntamiento.main, ["--dir", str(self.folder), "--es", str(Path(self.tmp.name) / "x.xml")],
                        now=morning(10))
        self.assertEqual(code, 1)
        self.assertFalse(self.folder.exists())

    def test_failed_optional_file_is_removed_not_kept_from_another_day(self):
        self.download()
        html = Path(self.tmp.name) / "error.html"
        html.write_text("<html>403 Forbidden</html>", encoding="utf-8")
        warnings = self.download({**FIXTURE_SOURCES, "eu": str(html), "json_eu": str(html)}, day=11)
        self.assertEqual(len(warnings), 2)
        self.assertFalse((self.folder / MUNICIPAL_FILES["eu"]).exists())
        self.assertFalse((self.folder / MUNICIPAL_FILES["json_eu"]).exists())
        self.assertTrue((self.folder / MUNICIPAL_FILES["json"]).exists())
        self.assertIn("2026-12-11", (self.folder / DOWNLOAD_INFO).read_text(encoding="utf-8"))


class MunicipalFolderTest(unittest.TestCase):
    """build_data.py --ayuntamiento: los ficheros valen 7 días, como el respaldo de §4.3."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.folder = self.dir / "ayuntamiento"
        self.out = self.dir / "site" / "data" / "agenda.json"
        descargar_ayuntamiento.download(self.folder, FIXTURE_SOURCES, morning(10))

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, today: str, *extra: str) -> int:
        args = ["--ayuntamiento", str(self.folder), "--out", str(self.out), "--offline", "--today", today,
                "--geocache", str(self.dir / "geocache.json"), "--geobilbao", "", *extra]
        code, _ = quiet(build_data.main, args)
        return code

    def agenda(self) -> dict:
        return build_data.load_agenda(self.out)

    def test_fresh_files_are_used_and_dated_by_the_download(self):
        self.assertEqual(self.build("2026-12-10", "--kulturklik", ""), 0)
        agenda = self.agenda()
        self.assertEqual(build_data.validate_agenda(agenda), [])
        self.assertEqual((agenda["fecha_feed"], agenda["fecha_ayuntamiento"]), ("2026-12-10", "2026-12-10"))
        self.assertEqual({e["fuente"] for e in agenda["eventos"]}, {"ayuntamiento"})

    def test_same_result_as_the_four_explicit_files(self):
        self.assertEqual(self.build("2026-12-10", "--kulturklik", ""), 0)
        with_folder = self.agenda()["eventos"]
        explicit = self.dir / "explicito" / "agenda.json"
        args = ["--es", FIXTURE_SOURCES["es"], "--eu", FIXTURE_SOURCES["eu"], "--json", FIXTURE_SOURCES["json"],
                "--json-eu", FIXTURE_SOURCES["json_eu"], "--kulturklik", "", "--out", str(explicit), "--offline",
                "--today", "2026-12-10", "--geocache", str(self.dir / "geocache.json"), "--geobilbao", ""]
        self.assertEqual(quiet(build_data.main, args)[0], 0)
        self.assertEqual(build_data.load_agenda(explicit)["eventos"], with_folder)

    def test_files_up_to_7_days_old_are_used(self):
        self.assertEqual(self.build("2026-12-17", "--kulturklik", ""), 0)
        agenda = self.agenda()
        self.assertEqual((agenda["fecha_feed"], agenda["fecha_ayuntamiento"]), ("2026-12-17", "2026-12-10"))
        municipal = [e for e in agenda["eventos"] if e["fuente"] == "ayuntamiento"]
        self.assertTrue(municipal)
        self.assertTrue(all(e["fin"] >= "2026-12-17" for e in municipal))

    def test_files_older_than_7_days_are_ignored(self):
        self.assertEqual(self.build("2026-12-18", *KK), 0)
        agenda = self.agenda()
        self.assertIsNone(agenda["fecha_ayuntamiento"])
        self.assertEqual({e["fuente"] for e in agenda["eventos"]}, {"kulturklik"})

    def test_missing_or_broken_download_info_means_only_kulturklik(self):
        (self.folder / DOWNLOAD_INFO).write_text('{"descargado": "ayer"}', encoding="utf-8")
        self.assertEqual(self.build("2026-12-10", *KK), 0)
        self.assertIsNone(self.agenda()["fecha_ayuntamiento"])
        shutil.rmtree(self.folder)
        self.assertEqual(self.build("2026-12-10", *KK), 0)
        self.assertEqual({e["fuente"] for e in self.agenda()["eventos"]}, {"kulturklik"})

    def test_does_not_reuse_the_previous_publication(self):
        # Con --ayuntamiento, el respaldo son los ficheros en bruto, no site/data/ de la ejecución anterior.
        self.assertEqual(self.build("2026-12-10", "--kulturklik", ""), 0)
        self.assertEqual(self.build("2026-12-18", *KK), 0)
        self.assertEqual({e["fuente"] for e in self.agenda()["eventos"]}, {"kulturklik"})

    def test_old_files_and_no_kulturklik_publish_nothing(self):
        self.assertEqual(self.build("2026-12-18", "--kulturklik", ""), 1)
        self.assertFalse(self.out.exists())

    def test_municipal_day_is_the_madrid_date_of_the_download(self):
        info = {"descargado": "2026-12-09T23:30:00+00:00"}  # 00:30 del 10 en Madrid
        (self.folder / DOWNLOAD_INFO).write_text(json.dumps(info), encoding="utf-8")
        self.assertEqual(self.build("2026-12-10", "--kulturklik", ""), 0)
        self.assertEqual(self.agenda()["fecha_ayuntamiento"], "2026-12-10")


class PublishedFallbackTest(unittest.TestCase):
    """--respaldo: si no se puede generar, se vuelve a escribir la agenda publicada, con sus fichas."""

    URL = "https://agendabotxera.eus/data/agenda.json"

    @classmethod
    def setUpClass(cls):
        cls.source_tmp = tempfile.TemporaryDirectory()
        source = Path(cls.source_tmp.name)
        cls.source = source / "publicada"
        args = [*sum((["--" + k.replace("_", "-"), v] for k, v in FIXTURE_SOURCES.items()), []), *KK,
                "--out", str(cls.source / "data" / "agenda.json"), "--offline", "--today", "2026-12-10",
                "--geocache", str(source / "geocache.json"), "--geobilbao", ""]
        assert quiet(build_data.main, args)[0] == 0

    @classmethod
    def tearDownClass(cls):
        cls.source_tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        shutil.copytree(self.source, self.dir / "publicada")
        self.published = self.dir / "publicada" / "data" / "agenda.json"
        self.out = self.dir / "site" / "data" / "agenda.json"
        self.requests: list[str] = []

    def tearDown(self):
        self.tmp.cleanup()

    def reader(self, url: str) -> bytes:
        """Sirve la publicación de self.published como si fuera Pages."""
        self.requests.append(url)
        parts = urlsplit(url)
        self.assertTrue(parts.query.startswith("t="), url)  # sin la caché de Pages
        relative = parts.path.removeprefix("/data/")
        path = self.published.parent / relative
        if not path.is_file():
            raise SourceError(f"No se puede descargar {url}: HTTP Error 404")
        return path.read_bytes()

    def build_without_kulturklik(self, *extra: str) -> tuple[int, str]:
        args = ["--ayuntamiento", str(self.dir / "no-hay"), "--kulturklik", str(self.dir / "kk-caido"),
                "--out", str(self.out), "--offline", "--geocache", str(self.dir / "geocache.json"),
                "--geobilbao", "", *extra]
        return quiet(build_data.main, args, reader=self.reader)

    def test_kulturklik_down_republishes_index_and_details(self):
        code, out = self.build_without_kulturklik("--respaldo", self.URL)
        self.assertEqual(code, 0)
        self.assertIn("::warning::", out)
        self.assertEqual(self.out.read_bytes(), self.published.read_bytes())
        published = sorted(p.name for p in (self.published.parent / "eventos").iterdir())
        restored = sorted(p.name for p in (self.out.parent / "eventos").iterdir())
        self.assertEqual(restored, published)
        for name in published:
            self.assertEqual((self.out.parent / "eventos" / name).read_bytes(),
                             (self.published.parent / "eventos" / name).read_bytes(), name)
        self.assertEqual(len(self.requests), 1 + len(published))

    def test_without_respaldo_fails_as_before(self):
        code, _ = self.build_without_kulturklik()
        self.assertEqual(code, 1)
        self.assertEqual(self.requests, [])
        self.assertFalse(self.out.exists())

    def test_missing_detail_fails_and_writes_nothing(self):
        details = sorted((self.published.parent / "eventos").iterdir())
        details[len(details) // 2].unlink()
        code, out = self.build_without_kulturklik("--respaldo", self.URL)
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)
        self.assertFalse(self.out.exists())

    def test_published_site_down_fails(self):
        self.published.unlink()
        code, _ = self.build_without_kulturklik("--respaldo", self.URL)
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())

    def test_invalid_published_agenda_fails(self):
        index = json.loads(self.published.read_text(encoding="utf-8"))
        index["eventos"][0]["id"] = "../../fuera"
        self.published.write_text(json.dumps(index), encoding="utf-8")
        self.assertEqual(self.build_without_kulturklik("--respaldo", self.URL)[0], 1)
        index["eventos"] = []
        self.published.write_text(json.dumps(index), encoding="utf-8")
        self.assertEqual(self.build_without_kulturklik("--respaldo", self.URL)[0], 1)
        self.assertFalse(self.out.exists())

    def test_successful_build_does_not_read_the_published_agenda(self):
        args = ["--ayuntamiento", str(self.dir / "no-hay"), *KK, "--out", str(self.out), "--offline",
                "--today", "2026-12-10", "--geocache", str(self.dir / "geocache.json"), "--geobilbao", "",
                "--respaldo", self.URL]
        self.assertEqual(quiet(build_data.main, args, reader=self.reader)[0], 0)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
