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
            files[0].write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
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

    def test_utf16_boms_preserve_csv_and_tsv_values(self):
        city = "\u6771\u4eac\U0001f680"
        for encoding in ("utf-16-be", "utf-16-le"):
            for sep in (",", "\t"):
                with self.subTest(encoding=encoding, delimiter=sep):
                    data = f"\ufeffName{sep}City\r\nAda{sep}{city}\r\n".encode(encoding)
                    expected = {"headers": ["Name", "City"], "rows": [{"City": city}]}
                    self.assertEqual(self.check(data, expected, sep).returncode, 0)
                    expected["rows"][0]["City"] = "wrong"
                    self.assertEqual(self.check(data, expected, sep).returncode, 1)

    def test_bad_utf16_and_utf32_do_not_fall_back_to_legacy_text(self):
        truncated = "\ufeffName,City\nAda,".encode("utf-16-be") + bytes([0])
        utf32 = "\ufeffName,City\nAda,Tokyo".encode("utf-32-le")
        for data in (truncated, utf32):
            with self.subTest(data=data):
                self.assertEqual(self.check(data, [{"City": "Tokyo"}], ",").returncode, 2)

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


    def test_static_report_schema_and_quoted_message(self):
        header = "file,line,column,ruleId,severity,category,jobId,message,estimatedSavings"
        result = self.check(header + '\r\nci.yml,4,3,CB01,info,cost,build,"Try ""fast"",\r\nthen rerun",0.002\r\n',
            {"headers": header.split(","), "rows": [{"message": 'Try "fast",\r\nthen rerun', "estimatedSavings": "0.002"}]}, ",")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_live_report_header_only(self):
        headers = "workflow,runs,actualSeconds,billedMinutes,roundUpTaxMinutes,roundUpTaxPercent,supersededMinutes,estimatedMonthlyCostUsd,estimatedMonthlyWasteUsd"
        result = self.check(headers + "\r\n", {"headers": headers.split(","), "rows": []}, ",")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Checked 0", result.stdout)

    def test_header_order_is_not_just_a_set(self):
        result = self.check("Cost;Workflow\n2;build\n",
            {"headers": ["Workflow", "Cost"], "rows": [{"Workflow": "build"}]})
        self.assertEqual(result.returncode, 1)
        self.assertIn("header order", result.stderr)

    def test_extra_unselected_column_breaks_schema(self):
        result = self.check("Workflow;Cost;Runner\nbuild;2;test\n",
            {"headers": ["Workflow", "Cost"], "rows": [{"Workflow": "build"}]})
        self.assertEqual(result.returncode, 1)
        self.assertIn("header order", result.stderr)

    def test_header_only_contract_rejects_nonempty_export(self):
        result = self.check("Workflow;Cost\nbuild;2\n",
            {"headers": ["Workflow", "Cost"], "rows": []})
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 data rows, expected 0", result.stderr)

    def test_contract_validates_header_names_and_selected_columns(self):
        for headers in ([], ["Workflow", "Workflow"], [" "], [123], ["Cost"]):
            result = self.check("Cost\n", {"headers": headers, "rows": [{"Workflow": "build"}]})
            self.assertEqual(result.returncode, 2)

    def test_unscoped_empty_legacy_fixture_still_invalid(self):
        self.assertEqual(self.check("Workflow;Cost\n", []).returncode, 2)


class ProjectionCheck(unittest.TestCase):
    def run_projection(self, source, actual, *drop):
        with tempfile.TemporaryDirectory() as folder:
            before = Path(folder) / "before.csv"
            after = Path(folder) / "after.csv"
            before.write_bytes(source.encode("utf-8"))
            after.write_bytes(actual.encode("utf-8"))
            args = [arg for name in drop for arg in ("--project-drop", name)]
            return subprocess.run(
                [sys.executable, str(Path(__file__).with_name("csv_field_roundtrip.py")),
                 str(after), str(before), *args],
                capture_output=True, text=True,
            )

    def test_middle_column_removed_without_reassigning_values(self):
        source = "id,input,unused,yield,cost\r\nM1,2,3,101,7\r\nM2,4,6,202,11\r\n"
        correct = "id,input,yield,cost\nM1,2,101,7\nM2,4,202,11\n"
        self.assertEqual(self.run_projection(source, correct, "unused").returncode, 0)
        for wrong in (correct.replace(",202,11", ",11,11"),
                      correct.replace("yield,cost", "cost,yield"),
                      "id,input,yield,cost\nM1,2,101,7\n"):
            with self.subTest(wrong=wrong):
                result = self.run_projection(source, wrong, "unused")
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("202", result.stderr)

    def test_two_columns_removed_from_header_only_source(self):
        self.assertEqual(self.run_projection("a,b,c\n", "b\n", "a", "c").returncode, 0)

    def test_projection_refuses_bad_source_or_drop(self):
        for source, drop in (("a,a\n", ["a"]), ("a,b\nx\n", ["a"]),
                             ("a,b\n", ["c"]), ("a,b\n", ["a", "a"]),
                             ("a,b\n", ["a", "b"])):
            with self.subTest(source=source, drop=drop):
                self.assertEqual(self.run_projection(source, "b\n", *drop).returncode, 2)


if __name__ == "__main__":
    unittest.main()
