"""Import del Anillo Verde (pipeline/tools/importar_anillo_verde.py) y site/planes/planes.json.

Sin red. Las fixtures de fixtures/anillo_verde/ son sintéticas (unos pocos puntos escritos a mano).
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import importar_anillo_verde as av  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "anillo_verde"
PLANES = Path(__file__).resolve().parents[2] / "site" / "planes" / "planes.json"
KM_LAT = 1 / 111.195  # grados de latitud por km, aproximado


def line(start, end, n):
    """n+1 puntos en línea recta entre start y end, sin altitud."""
    return [(start[0] + (end[0] - start[0]) * i / n, start[1] + (end[1] - start[1]) * i / n, None) for i in range(n + 1)]


class ParseGpxTest(unittest.TestCase):
    def test_gpx11_with_namespace_and_several_tracks(self):
        tracks = av.parse_gpx((FIXTURES / "gpx11_ns.gpx").read_bytes())
        self.assertEqual([name for name, _ in tracks], ["Tramo A", "Tramo B"])
        self.assertEqual(tracks[0][1][0], (43.26, -2.93, 10.0))

    def test_gpx10_routes(self):
        [(name, points)] = av.parse_gpx((FIXTURES / "gpx10_rte.gpx").read_bytes())
        self.assertEqual((name, len(points), points[-1][2]), ("Ruta", 3, 7.0))

    def test_without_namespace_or_elevation(self):
        [(_, points)] = av.parse_gpx((FIXTURES / "sin_ns.gpx").read_bytes())
        self.assertEqual(points, [(43.27, -2.95, None), (43.271, -2.951, None)])
        self.assertIsNone(av.elevation_gain(points))

    def test_no_points_is_an_error(self):
        with self.assertRaises(av.ImportError_):
            av.parse_gpx((FIXTURES / "vacio.gpx").read_bytes())

    def test_select_tracks_by_name(self):
        tracks = av.parse_gpx((FIXTURES / "gpx11_ns.gpx").read_bytes())
        self.assertEqual(len(av.select_tracks(tracks, ("Tramo B",), "x")), 1)
        with self.assertRaises(av.ImportError_):
            av.select_tracks(tracks, ("Otro",), "x")
        with self.assertRaises(av.ImportError_):
            av.select_tracks(tracks, None, "x")  # varios tracks sin decir cuáles


class CalculationsTest(unittest.TestCase):
    def test_one_km_along_a_meridian(self):
        points = line((43.25, -2.93), (43.25 + KM_LAT, -2.93), 10)
        self.assertAlmostEqual(av.distance_km(points), 1.0, delta=0.005)

    def test_noise_does_not_add_up_but_a_climb_does(self):
        noise = [(0, 0, 100 + (2 if i % 2 else -2)) for i in range(50)]
        self.assertEqual(av.elevation_gain(noise), 0)
        climb = [(0, 0, 100 + i) for i in range(101)]
        self.assertEqual(av.elevation_gain(climb), 100)
        noisy_climb = [(0, 0, 100 + i + (2 if i % 2 else -2)) for i in range(101)]
        self.assertAlmostEqual(av.elevation_gain(noisy_climb), 100, delta=5)

    def test_simplify_keeps_ends_and_straightens_a_line(self):
        points = line((43.25, -2.95), (43.26, -2.94), 40)
        simplified = av.simplify(points, 5)
        self.assertEqual(simplified, [points[0], points[-1]])
        bent = points[:20] + [(points[20][0] + 0.001, points[20][1], None)] + points[21:]
        self.assertIn(bent[20], av.simplify(bent, 5))
        self.assertEqual((av.simplify(bent, 5)[0], av.simplify(bent, 5)[-1]), (bent[0], bent[-1]))


class SanityTest(unittest.TestCase):
    # Anillo sintético: etapa 1 de A a B (unos 15 km hacia el norte) y etapa 2 de vuelta por el este.
    A, B = (43.10, -2.90), (43.235, -2.90)
    stage1 = line(A, B, 30)
    stage2 = line(B, (43.235, -2.80), 10)[:-1] + line((43.235, -2.80), (43.10, -2.80), 30)[:-1] + line((43.10, -2.80), A, 10)
    ring = [stage1, stage2]
    ring_km = av.distance_km(stage1) + av.distance_km(stage2)

    def test_consistent_ring(self):
        self.assertEqual(av.check_sanity(self.ring, self.stage1, self.stage2, self.ring_km), [])

    def test_reversed_stage_fails_and_says_so(self):
        reversed2 = list(reversed(self.stage2))
        problems = av.check_sanity([self.stage1, reversed2], self.stage1, reversed2, self.ring_km)
        self.assertTrue(any("Bolueta" in p for p in problems))
        self.assertTrue(any("al revés" in p for p in problems))

    def test_ring_of_20_km_fails(self):
        problems = av.check_sanity(self.ring, self.stage1, self.stage2, ring_km=20)
        self.assertTrue(any("debería medir 20" in p for p in problems))

    def test_stages_that_do_not_add_up_fail(self):
        short2 = self.stage2[: len(self.stage2) // 2]
        problems = av.check_sanity(self.ring, self.stage1, short2, self.ring_km)
        self.assertTrue(any("Las etapas suman" in p for p in problems))


class MetaTest(unittest.TestCase):
    def test_titles_descriptions_and_date(self):
        raw = json.dumps({"@graph": [{
            "@type": "dcat:Dataset",
            "dct:title": [{"@language": "es", "@value": "Anillo verde de Bilbao - Etapa 2"},
                          {"@language": "eu", "@value": "Bilboko Inguruko Berdegunea - 2. etapa"}],
            "dct:description": [{"@language": "es", "@value": "<p>Primero &amp; segundo.</p><p>Otro<br>párrafo.</p>"}],
            "dct:modified": {"@type": "xsd:dateTime", "@value": "2020-11-24T00:00:00+01:00"},
        }]}).encode()
        meta = av.parse_meta(raw)
        self.assertEqual(meta["titulo"], {"es": "Anillo Verde de Bilbao — Etapa 2", "eu": "Bilboko Inguruko Berdegunea — 2. etapa"})
        self.assertEqual(meta["descripcion"], {"es": "Primero & segundo.\n\nOtro párrafo.", "eu": None})
        self.assertEqual(meta["actualizado"], "2020-11-24")


class PublishedFileTest(unittest.TestCase):
    """site/planes/planes.json, versionado: lo comprueban también «Tests» y «Publicar»."""

    @classmethod
    def setUpClass(cls):
        cls.raw = PLANES.read_bytes()
        cls.data = json.loads(cls.raw)

    def test_size(self):
        self.assertLess(len(self.raw), av.MAX_BYTES)

    def test_model(self):
        self.assertIsInstance(self.data["generado"], str)
        plans = self.data["planes"]
        ids = [p["id"] for p in plans]
        self.assertEqual(ids, ["anillo-verde", "anillo-verde-etapa-1", "anillo-verde-etapa-2"])
        self.assertEqual(len(ids), len(set(ids)))
        keys = {"id", "tipo", "titulo", "descripcion", "circular", "distancia_km", "desnivel_m", "altitud_min_m",
                "altitud_max_m", "salida", "llegada", "trazado", "gpx_url", "fuente_url", "fuente", "licencia",
                "actualizado_fuente"}
        for plan in plans:
            with self.subTest(plan=plan["id"]):
                self.assertEqual(set(plan), keys)
                self.assertEqual(plan["tipo"], "paseo")
                self.assertTrue(plan["titulo"]["es"])
                self.assertTrue(plan["descripcion"]["es"])
                self.assertIsInstance(plan["circular"], bool)
                self.assertIsInstance(plan["distancia_km"], (int, float))
                self.assertTrue(plan["desnivel_m"] is None or isinstance(plan["desnivel_m"], int))
                self.assertEqual(plan["licencia"], "CC BY 3.0 ES")
                self.assertTrue(plan["fuente"] and plan["fuente_url"].startswith("https://datos.gob.es/"))
                self.assertTrue(plan["gpx_url"].startswith("https://www.bilbao.eus/"))
                self.assertTrue(plan["salida"]["nombre"]["es"])
                self.assertEqual(plan["llegada"] is None, plan["circular"])
                self.assertGreaterEqual(len(plan["trazado"]), 2)
                points = plan["trazado"] + [plan["salida"]["coords"]] + ([plan["llegada"]["coords"]] if plan["llegada"] else [])
                for lat, lon in points:
                    self.assertTrue(43.15 < lat < 43.35 and -3.05 < lon < -2.80, (lat, lon))


if __name__ == "__main__":
    unittest.main()
