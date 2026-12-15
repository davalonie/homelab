"""Contrato entre el lector SQL, el archivo privado y la vista de Grafana."""

import re
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "colectores"))
from sql_canal import GROUPS, PREFIX, parse, render
from vista_sql import build


class Canal(unittest.TestCase):
    def test_completo(self):
        values = parse(b"3|2|1|0|123\n2|8192|4096|512|127|0|11|.001000|1.234567\n")
        self.assertEqual(len(values), 14)
        self.assertEqual(values["write_stall_seconds_total"], 1.234567)
        text = render(values, 1234)
        self.assertEqual(text.count(" counter\n"), 4)
        self.assertEqual(text.count(" gauge\n"), 11)
        self.assertNotIn("{", text)
        self.assertIn(PREFIX + "timestamp_seconds 1234\n", text)
        panels = {p["id"]: p for p in build()["panels"]}
        for panel in panels.values():
            for t in panel.get("targets", []):
                self.assertIn(PREFIX + "timestamp_seconds", t["expr"])
                self.assertNotIn('job="mssql"', t["expr"])
        expected = {k for group in GROUPS for k in group}
        self.assertEqual(set(values), expected)
        counted = re.search(PREFIX + r"\(([^)]+)\)", panels[1]["targets"][0]["expr"])
        self.assertEqual(set(counted.group(1).split("|")), expected)

    def test_parcial(self):
        self.assertEqual(parse(b"X\nX\n"), {})
        self.assertEqual(len(parse(b"1|0|0|0|900\nX\n")), 5)
        self.assertEqual(len(parse(b"X\n1|8|4|2|0|0|0|.0|.0\n")), 9)

    def test_rechaza(self):
        for row in (
            b"",
            b"X\n",
            b"X\nX\nX",
            b"1|2|3|4|NaN\nX",
            b"nombre\nX",
            b"X\n1|8|4|2|3|0|0|.0|.0",
            b"X\nX\n# HELP",
            b"0" * 800,
        ):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(row)


if __name__ == "__main__":
    unittest.main()
