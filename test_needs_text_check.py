import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from needs_text_check import check

SOURCE = 'ID,ASIL,Build,Notes\n1,"false",1.10,"x\ny"\n2,ASIL-B,0017,\n'
MATCH = {"CSV_2":{"asil":"ASIL-B","build":"0017","notes":""},
         "CSV_1":{"asil":"false","build":"1.10","notes":"x\ny"},
         "OTHER":{"asil":False}}

def document(needs):
    return {"versions":{"v1":{"needs":needs},"v2":{"needs":{}}}}

def inspect(data=SOURCE, needs=MATCH):
    return check(io.StringIO(data), document(needs), "v1", "ID", "CSV_",
                 {"ASIL":"asil","Build":"build","Notes":"notes"})

class NeedsTextTest(unittest.TestCase):
    def test_exact_even_with_reordering_and_unrelated_needs(self):
        self.assertEqual(inspect(), (2, []))

    def test_bool_decimal_and_padded_integer_are_detected_without_leaking_values(self):
        changed = {"CSV_1":{**MATCH["CSV_1"],"asil":False,"build":1.1},
                   "CSV_2":{**MATCH["CSV_2"],"build":17}}
        _, issues = inspect(needs=changed)
        self.assertEqual([x.rsplit(" ",1)[-1] for x in issues], ["bool","float","int"])
        for secret in ("false","1.10","0017","CSV_1"):
            self.assertNotIn(secret, "\n".join(issues))

    def test_missing_need_and_missing_field(self):
        self.assertEqual(inspect(needs={"CSV_1":{"asil":"false","build":"1.10"}})[1],
                        ["CSV data row 1, selected field 3: missing",
                         "CSV data row 2: matching need missing or invalid"])

    def test_malformed_or_duplicate_csv(self):
        for data in ("ID,ASIL,Build,Notes\n1,no\n", SOURCE+"2,ASIL-C,x,\n"):
            with self.assertRaises(ValueError):
                inspect(data)

    def test_version_must_be_explicitly_valid(self):
        with self.assertRaisesRegex(ValueError,"selected version"):
            check(io.StringIO(SOURCE), document(MATCH), "absent", "ID", "", {"ASIL":"asil"})

    def test_cli_returns_zero_one_two(self):
        script = Path(__file__).with_name("needs_text_check.py")
        with tempfile.TemporaryDirectory() as out:
            csv_path = Path(out)/"input.csv"
            needs_path = Path(out)/"needs.json"
            csv_path.write_bytes(SOURCE.encode())
            args = [sys.executable,str(script),str(csv_path),str(needs_path),"--version","v1",
                    "--id-column","ID","--id-prefix","CSV_","--text","ASIL=asil"]
            for data, code in ((json.dumps(document(MATCH)),0),
                               (json.dumps(document({})),1),
                               ('{"versions":{},"versions":{}}',2)):
                needs_path.write_text(data,encoding="utf-8")
                out = subprocess.run(args,capture_output=True,check=False)
                self.assertEqual(out.returncode,code,out.stderr)

if __name__ == "__main__":
    unittest.main()
