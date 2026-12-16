"""URL pública en el dominio propio agendabotxera.eus (SPECS §4.6 y §12, 15-12-2026).

Todas las URL absolutas de la web, la alerta y el script de actualización apuntan al dominio,
y robots.txt y sitemap.xml coinciden con los hreflang de index.html.
"""

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
DOMAIN = "https://agendabotxera.eus/"
OLD_HOST = b"debilbao.github.io"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9", "xhtml": "http://www.w3.org/1999/xhtml"}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def hreflangs() -> dict[str, str]:
    links = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', read(SITE / "index.html"))
    return dict(links)


class DominioTest(unittest.TestCase):
    def test_index_urls(self) -> None:
        html = read(SITE / "index.html")
        links = hreflangs()
        self.assertEqual(set(links), {"es", "eu", "en", "fr", "x-default"})
        for lang in ("es", "eu", "en", "fr"):
            self.assertEqual(links[lang], f"{DOMAIN}?lang={lang}")
        og = re.findall(r'<meta property="og:(url|image)" content="([^"]+)">', html)
        self.assertEqual({name for name, _ in og}, {"url", "image"})
        for url in [*links.values(), *(value for _, value in og)]:
            self.assertTrue(url.startswith(DOMAIN), url)
        self.assertNotIn('rel="canonical"', html, "sin canonical: lo hacen los hreflang (SPECS §12)")

    def test_alert_and_update_script(self) -> None:
        health = re.findall(r'^PAGES_URL = "([^"]+)"', read(ROOT / "pipeline" / "health.py"), re.M)
        salud = re.findall(r'^\s+default: "([^"]+)"', read(ROOT / ".github" / "workflows" / "salud.yml"), re.M)
        site_url = re.findall(r'^SITE_URL="([^"]+)"', read(ROOT / "scripts" / "actualizar.sh"), re.M)
        self.assertEqual(health, [DOMAIN + "data/agenda.json"])
        self.assertEqual(salud, health)
        self.assertEqual(site_url, [DOMAIN])

    def test_robots_points_to_sitemap(self) -> None:
        lines = read(SITE / "robots.txt").splitlines()
        self.assertIn("Sitemap: " + DOMAIN + "sitemap.xml", lines)
        self.assertNotIn("Disallow: /", lines)

    def test_sitemap_matches_hreflang(self) -> None:
        root = ET.parse(SITE / "sitemap.xml").getroot()
        links = hreflangs()
        urls = root.findall("sm:url", NS)
        locs = [url.findtext("sm:loc", namespaces=NS) for url in urls]
        self.assertEqual(sorted(locs), sorted(links.values()))
        for url in urls:
            alternates = {a.get("hreflang"): a.get("href") for a in url.findall("xhtml:link", NS)}
            self.assertEqual(alternates, links)
            self.assertIsNone(url.find("sm:lastmod", NS), "sin lastmod (SPECS §12)")

    def test_site_does_not_name_old_host(self) -> None:
        skip = {SITE / "data", SITE / "planes"}
        found = [
            str(path.relative_to(ROOT))
            for path in SITE.rglob("*")
            if path.is_file() and not any(parent in skip for parent in path.parents) and OLD_HOST in path.read_bytes()
        ]
        self.assertEqual(found, [])

    def test_robots_and_sitemap_not_in_shell(self) -> None:
        sw = read(SITE / "sw.js")
        self.assertNotIn("robots.txt", sw)
        self.assertNotIn("sitemap.xml", sw)


if __name__ == "__main__":
    unittest.main()
