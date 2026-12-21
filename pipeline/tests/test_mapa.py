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


NATIVE_INSERT_RE = re.compile(r"\.(append|prepend|replaceChildren)\s*\(")
CLOSING = {")": "(", "]": "[", "}": "{"}


def skip_string(text: str, start: int) -> int:
    quote = text[start]
    pos = start + 1
    while pos < len(text):
        if text[pos] == "\\":
            pos += 2
        elif text[pos] == quote:
            return pos + 1
        else:
            pos += 1
    return pos


def skip_comment(text: str, start: int) -> int:
    if text.startswith("//", start):
        end = text.find("\n", start + 2)
        return len(text) if end < 0 else end + 1
    end = text.find("*/", start + 2)
    return len(text) if end < 0 else end + 2


def call_arguments(text: str, opening: int) -> list[str]:
    """Argumentos de una llamada, sin separar los que están dentro de otra llamada."""
    args = []
    start = opening + 1
    pos = start
    stack = []
    while pos < len(text):
        char = text[pos]
        if char in "'\"`":
            pos = skip_string(text, pos)
            continue
        if text.startswith(("//", "/*"), pos):
            pos = skip_comment(text, pos)
            continue
        if char in "([{":
            stack.append(char)
        elif char in ")]}":
            if char == ")" and not stack:
                args.append(text[start:pos])
                return args
            if stack and stack[-1] == CLOSING[char]:
                stack.pop()
        elif char == "," and not stack:
            args.append(text[start:pos])
            start = pos + 1
        pos += 1
    raise AssertionError("Llamada de inserción sin cerrar")


def has_direct_text(argument: str) -> bool:
    """Detecta literales del argumento, incluidos los de un condicional, no los de h()."""
    pos = 0
    stack = []
    while pos < len(argument):
        char = argument[pos]
        if char in "'\"`":
            if not stack:
                return True
            pos = skip_string(argument, pos)
            continue
        if argument.startswith(("//", "/*"), pos):
            pos = skip_comment(argument, pos)
            continue
        if char in "([{":
            stack.append(char)
        elif char in ")]}":
            if stack and stack[-1] == CLOSING[char]:
                stack.pop()
        pos += 1
    return False


class NearMapTest(unittest.TestCase):
    def test_permanent_candidates_use_the_same_near_as_the_list(self) -> None:
        app = read("js/app.js")
        body = function_body(app, "function mapEvents(")
        self.assertIn("matches(e, state, { near: view.near })", body)
        self.assertNotIn("matches(e, state)", body)
        self.assertIn("buildView(events, state, now.date, now.time, state.lang, nearParam())", app)
        filters = read("js/filters.js")
        self.assertIn("if (near) near = { ...near, dist: distanceFn(near) };", filters)
        self.assertIn("return { sections: rest, featured, total, candidates, near, excluded };", filters)

    def test_featured_events_keep_their_pin(self) -> None:
        # «Destacado hoy» saca el evento de las secciones, pero el mapa no cambia (SPECS §5.2).
        body = function_body(read("js/app.js"), "function mapEvents(")
        self.assertIn("for (const { event } of view.featured || []) items.set(event.id, event);", body)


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


class DomInsertionTest(unittest.TestCase):
    def test_native_insertions_do_not_receive_text_literals(self) -> None:
        offenders = []
        for path in sorted((SITE / "js").glob("*.js")):
            source = path.read_text(encoding="utf-8")
            for match in NATIVE_INSERT_RE.finditer(source):
                for argument in call_arguments(source, match.end() - 1):
                    if has_direct_text(argument):
                        line = source.count("\n", 0, match.start()) + 1
                        offenders.append(f"{path.name}:{line}: .{match.group(1)}({argument.strip()})")
        self.assertEqual([], offenders)

    def test_map_is_updated_before_the_missing_location_note(self) -> None:
        body = function_body(read("js/app.js"), "function syncMap(")
        self.assertLess(body.rindex("ensureMap().then("), body.index("map.missing"))


if __name__ == "__main__":
    unittest.main()
