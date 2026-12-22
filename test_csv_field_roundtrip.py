import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("csv_field_roundtrip.py")


class CLI(unittest.TestCase):
    def check(self, content, expected, delimiter=";"):
        with tempfile.TemporaryDirectory() as d:
            files = [Path(d) / x for x in ("export.csv", "expected.json")]
            files[0].write_bytes(content.encode("utf-8"))
            files[1].write_text(json.dumps(expected), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), *map(str, files), "--delimiter", delimiter],
                capture_output=True, text=True, check=False,
            )

    def test_schedule_unquoted(self):
        result = self.check(
            'Schedule;TaskName;WBS;TaskType;StartDate;FinishDate;AssignedElements\n'
            'Main;Walls; "north" side;1;Task;2026-01-01;2026-01-02;0\n',
            [{"TaskName": 'Walls; "north" side'}],
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("8 fields, expected 7", result.stderr)

    def test_cost_unquoted(self):
        result = self.check(
            'Schedule;CostCode;Name;UnitRate;Quantity;UnitBasis;TotalCost;Currency;AssignedElements\n'
            'Main;1;Slab; grade "A";10;1;m2;10;USD;0\n',
            [{"Name": 'Slab; grade "A"'}],
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("10 fields, expected 9", result.stderr)

    def test_quotes_multiline_and_bom(self):
        result = self.check(
            '\ufeffName;Code\r\n"Walls; ""north""\r\nside";1\r\nOrdinary;2\r\n',
            [{"Name": 'Walls; "north"\r\nside', "Code": "1"}, {"Name": "Ordinary"}],
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Checked 2", result.stdout)

    def test_width_alone_cannot_catch_wrong_text(self):
        result = self.check("Name;Code\nWall;1\n", [{"Name": "Walls"}])
        self.assertEqual(result.returncode, 1)
        self.assertIn("value differs", result.stderr)

    def test_dropped_line(self):
        result = self.check("Name;Code\nWall;1\n", [{"Name": "Wall"}, {"Name": "Slab"}])
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 data rows, expected 2", result.stderr)

    def test_duplicate_header_and_missing_selector(self):
        for header in ("Name;Name", "First;Last"):
            result = self.check(header + "\nA;B\n", [{"Name": "A"}])
            self.assertEqual(result.returncode, 2)

    def test_broken_quote(self):
        result = self.check('Name;Code\n"broken;1\n', [{"Name": "broken"}])
        self.assertEqual(result.returncode, 1)
        self.assertIn("parse error", result.stderr)

    def test_tab_delimiter(self):
        result = self.check("Name\tCode\nWall\t1\n", [{"Name": "Wall"}], "\t")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
