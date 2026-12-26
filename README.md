# CSV Field Roundtrip

Check a CSV export against a small JSON fixture. Catch split fields, missing or extra rows, and changed text even when column counts still match. Useful in exporter regression tests without a third-party dependency.

With Python 3, run:

    python csv_field_roundtrip.py fixtures/example.csv fixtures/expected.json --delimiter ";"
    python -m unittest -v

The JSON is a nonempty array of objects, one per expected data row, in file order. Each object selects the named columns to compare as strings. A multiline field is counted as one record. Embedded LF and CRLF are compared exactly, and UTF-8 is accepted with or without a BOM, and UTF-16 is accepted with an explicit big- or little-endian BOM. UTF-32 and invalid byte sequences are rejected; byte order is never guessed. Unselected fields are checked for width only; this is not a repair tool or a universal CSV dialect detector.

Exit codes: 0 for a match, 1 for a mismatch or CSV parse error, 2 for bad input or invocation. The checker reads both files without changing them. Diagnostic output omits cell contents.

The tests include synthetic schedule and cost exports with 8 fields under 7 headers and 10 under 9, matching the failure shape discussed in [IfcIO #127](https://github.com/IOExtend/IfcIO/issues/127). They do not execute IfcIO or verify an upstream patch.

To check the exact column order as well, use an object fixture instead of the
legacy array. For example:

    {"headers": ["workflow", "runs"], "rows": [{"workflow": "build", "runs": "2"}]}

Use `"rows": []` with an explicit header to validate a report with no findings.
Check static and live reports with separate fixtures because their columns
differ. A reordered or additional column is a mismatch even if the selected
values still match. The synthetic static/live cases cover header contracts
and comma, quote and newline preservation; they do not run ci-burn or verify
how spreadsheet applications interpret cell values.

### Check a column removal

Capture the table before removal and the data actually passed to the next step
after removal. The checker builds expected headers and values from the first
capture by name, then compares them with the second:

    python csv_field_roundtrip.py solver-input.csv before-removal.csv --project-drop unused

Repeat the flag to drop several named columns. The remaining header order,
row order, row count and every cell must match. A malformed source or unknown
column is a configuration failure (2); unexpected output is a mismatch (1).
For a GUI regression, capture the solver or exporter input, not another copy
of the rendered table. The synthetic example detects a shifted value even
with correct-looking headers; it does not run the application or solver.

### Check that a CSV import preserves selected Sphinx-Needs text fields

Run this after the importer creates its `needs.json` and before loading the
result into Sphinx-Needs:

    python needs_text_check.py fixtures/needs-input.csv fixtures/needs-coerced.json --version demo --id-prefix CSV_ --text Safety=safety --text "Build version=build_version"

This fixture fails. Replace the second path with `fixtures/needs-text.json` for
the passing control. Use the actual version key, ID column (`--id-column` if not
`id`), ID prefix and field names from your importer. Records are matched by ID,
not order. Select only columns whose contract is textual. The check flags typed
values, changed text and missing fields without showing IDs or source contents.
Additional JSON records and unselected fields are not checked. Exit 0 means
selected fields match, 1 means mismatch, and 2 means invalid inputs. It never
rewrites either file.

The fictional sample models [ubConnect #17](https://github.com/useblocks/ubconnect-pub/issues/17)
and the [documented conversion behavior](https://ubconnect.useblocks.com/v0.19.0/features/csv.html#field-mapping).
No ubConnect binary or Sphinx build was run.
