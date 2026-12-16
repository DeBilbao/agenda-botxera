"""Tests de pipeline/tools/subir_version.py, con un site/ mínimo en una carpeta temporal."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import subir_version  # noqa: E402

SW = (
    "const VERSION = 'v5'; // v5: cinco. v4: cuatro. v3: tres\n"
    "const SHELL = [\n"
    "  'js/a.js?v=5',\n"
    "  'js/a.js?v=5',\n"
    "];\n"
)
INDEX = '<script src="js/a.js?v=5"></script>\n'
APP_JS = b"import { x } from './b.js?v=5';\r\nconst y = 1;\r\n"
DATA_ONE = '"https://www.youtube.com/watch?v=abc123"\n'
DATA_TWO = '{"url": "algo?v=5"}\n'
LEAFLET = "// Leaflet con ?v=5\n"


def build_site(root: Path) -> None:
    files = {
        "sw.js": SW.encode("utf-8"),
        "index.html": INDEX.encode("utf-8"),
        "js/a.js": APP_JS,
        "data/eventos/1.json": DATA_ONE.encode("utf-8"),
        "data/eventos/2.json": DATA_TWO.encode("utf-8"),
        "vendor/leaflet/leaflet.js": LEAFLET.encode("utf-8"),
    }
    for rel, raw in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class SubirVersionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.site = Path(self.tmp.name) / "site"
        self.site.mkdir()
        build_site(self.site)

    def run_main(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = subir_version.main(["--site", str(self.site), *args])
        return code, out.getvalue()

    def test_subida_y_directorios_excluidos(self) -> None:
        before = snapshot(self.site)
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("const VERSION = 'v6';", (self.site / "sw.js").read_text(encoding="utf-8"))
        self.assertEqual((self.site / "sw.js").read_text(encoding="utf-8").count("?v=6"), 2)
        self.assertIn('js/a.js?v=6', (self.site / "index.html").read_text(encoding="utf-8"))
        self.assertIn("./b.js?v=6", (self.site / "js/a.js").read_text(encoding="utf-8"))
        after = snapshot(self.site)
        for rel in ("data/eventos/1.json", "data/eventos/2.json", "vendor/leaflet/leaflet.js"):
            self.assertEqual(after[rel], before[rel], rel)

    def test_conserva_crlf(self) -> None:
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        raw = (self.site / "js/a.js").read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertEqual(raw, APP_JS.replace(b"?v=5", b"?v=6"))

    def test_nota_conserva_tres_entradas(self) -> None:
        code, _ = self.run_main("--nota", "seis")
        self.assertEqual(code, 0)
        line = (self.site / "sw.js").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(line, "const VERSION = 'v6'; // v6: seis. v5: cinco. v4: cuatro")

    def test_sin_nota_no_cambia_comentario(self) -> None:
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("sin nota: el comentario de VERSION no cambia", out)
        line = (self.site / "sw.js").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(line, "const VERSION = 'v6'; // v5: cinco. v4: cuatro. v3: tres")

    def test_a_mayor_y_menor(self) -> None:
        code, _ = self.run_main("--a", "9")
        self.assertEqual(code, 0)
        self.assertIn("const VERSION = 'v9';", (self.site / "sw.js").read_text(encoding="utf-8"))
        self.assertEqual((self.site / "index.html").read_text(encoding="utf-8").count("?v=9"), 1)
        for target in ("5", "4"):
            with self.subTest(target=target):
                sub = Path(self.tmp.name) / f"site-{target}"
                sub.mkdir()
                build_site(sub)
                before = snapshot(sub)
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = subir_version.main(["--site", str(sub), "--a", target])
                self.assertEqual(code, 1)
                self.assertEqual(snapshot(sub), before)

    def test_simular_no_escribe(self) -> None:
        before = snapshot(self.site)
        code, out = self.run_main("--simular", "--nota", "seis")
        self.assertEqual(code, 0)
        self.assertIn("(simulación: no se ha escrito nada)", out)
        self.assertEqual(snapshot(self.site), before)

    def test_comprobar_bien_y_mal(self) -> None:
        code, out = self.run_main("--comprobar")
        self.assertEqual(code, 0)
        self.assertIn("Todo en v5 (4 URL en 3 ficheros).", out)
        before = snapshot(self.site)
        app = self.site / "js/a.js"
        app.write_bytes(app.read_bytes() + b"// ?v=4\r\n")
        with_loose = snapshot(self.site)
        code, out = self.run_main("--comprobar")
        self.assertEqual(code, 1)
        self.assertIn("js/a.js:", out)
        self.assertEqual(snapshot(self.site), with_loose)
        self.assertNotEqual(with_loose, before)

    def test_subida_con_desfase_no_escribe_nada(self) -> None:
        app = self.site / "js/a.js"
        app.write_bytes(app.read_bytes() + b"// ?v=4\r\n")
        before = snapshot(self.site)
        code, out = self.run_main("--nota", "seis")
        self.assertEqual(code, 1)
        self.assertIn("js/a.js:", out)
        self.assertEqual(snapshot(self.site), before)

    def test_comprobar_no_admite_nota(self) -> None:
        before = snapshot(self.site)
        code, _ = self.run_main("--comprobar", "--nota", "seis")
        self.assertEqual(code, 1)
        self.assertEqual(snapshot(self.site), before)

    def test_site_real_esta_en_la_misma_version(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = subir_version.main(["--comprobar"])
        self.assertEqual(code, 0)
        self.assertIn("Todo en v", out.getvalue())


if __name__ == "__main__":
    unittest.main()
