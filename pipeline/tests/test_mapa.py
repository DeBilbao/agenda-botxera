"""Filtros del mapa y foco de los minimapas (tests estáticos de site/js)."""

import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"


def read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def function_body(text: str, signature: str) -> str:
    match = re.search(rf"{re.escape(signature)}.*?\n\}}", text, re.S)
    assert match, signature
    return match.group(0)


class NearMapTest(unittest.TestCase):
    def test_permanent_candidates_use_the_same_near_as_the_list(self) -> None:
        app = read("js/app.js")
        body = function_body(app, "function mapEvents(")
        self.assertIn("matches(e, state, { near: view.near })", body)
        self.assertNotIn("matches(e, state)", body)
        self.assertIn("buildView(events, state, now.date, now.time, state.lang, nearParam())", app)
        filters = read("js/filters.js")
        self.assertIn("if (near) near = { ...near, dist: distanceFn(near) };", filters)
        self.assertIn("return { sections, total, candidates, near, excluded };", filters)


class MiniMapTest(unittest.TestCase):
    def test_attribution_links_are_not_focusable_in_minimaps(self) -> None:
        source = read("js/map.js")
        helper = function_body(source, "function removeAttributionTabStops(")
        self.assertIn("map.attributionControl.getContainer()", helper)
        self.assertIn("querySelectorAll('a')", helper)
        self.assertIn("setAttribute('tabindex', '-1')", helper)
        for name in ("renderMiniMap", "renderPlaceMap", "renderRouteMap"):
            with self.subTest(function=name):
                body = function_body(source, f"export async function {name}(")
                self.assertIn("removeAttributionTabStops(map);", body)
                self.assertLess(body.index("addAttribution("), body.index("removeAttributionTabStops(map);"))


if __name__ == "__main__":
    unittest.main()
