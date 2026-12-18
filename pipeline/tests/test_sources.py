"""Lectura de las fuentes: IDs seguros antes de normalizar (SPECS §4.4)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sources import parse_xml_events, valid_event_id  # noqa: E402


class EventIdTest(unittest.TestCase):
    def test_format_and_length_boundaries(self):
        for value in ("a", "A", "0", "_", "-", "a" * 64):
            with self.subTest(value=value):
                self.assertTrue(valid_event_id(value))
        for value in ("", "a" * 65, "../fuera", "bad id", "á", None, 123):
            with self.subTest(value=value):
                self.assertFalse(valid_event_id(value))


class XmlEventsTest(unittest.TestCase):
    def test_unsafe_ids_are_counted_and_skipped(self):
        ids = ("valido_1", "../fuera", "", "a" * 65, "A-2")
        raw = ("<eventos>" + "".join(f"<evento><id>{eid}</id></evento>" for eid in ids) + "</eventos>").encode()
        stats = {"no_validos": 0}
        events = parse_xml_events(raw, stats=stats)
        self.assertEqual([event["id"] for event in events], ["valido_1", "A-2"])
        self.assertEqual(stats, {"no_validos": 3})


if __name__ == "__main__":
    unittest.main()
