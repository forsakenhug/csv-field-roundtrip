"""Check selected CSV columns against exact JSON fixture values."""
import argparse
import codecs
import csv
import io
import json
import sys
from pathlib import Path


def delimited_text(path):
    """Decode explicit UTF-16 byte order; otherwise require UTF-8."""
    raw = path.open("rb")
    try:
        prefix = raw.peek(4)[:4]
        if prefix.startswith((codecs.BOM_UTF32_BE, codecs.BOM_UTF32_LE)):
            raise ValueError("UTF-32 CSV is not supported")
        encoding = "utf-16" if prefix.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)) else "utf-8-sig"
        return io.TextIOWrapper(raw, encoding=encoding, newline="")
    except BaseException:
        raw.close()
        raise


def inspect(path, delimiter, expected):
    expected_header = None
    if isinstance(expected, dict):
        if set(expected) != {"headers", "rows"}:
            raise ValueError("schema fixture must contain exactly headers and rows")
        expected_header, expected = expected["headers"], expected["rows"]
        if (not isinstance(expected_header, list) or not expected_header or
            any(not isinstance(name, str) or not name.strip() for name in expected_header) or
            len(set(expected_header)) != len(expected_header)):
            raise ValueError("schema headers must be unique nonblank strings")
    if (not isinstance(expected, list) or (expected_header is None and not expected) or
        any(not isinstance(row, dict) or not row or
            not all(isinstance(value, str) for value in row.values())
            for row in expected)):
        raise ValueError("fixture rows must be objects with selected string values")
    selected = {key for row in expected for key in row}
    if expected_header is not None and selected - set(expected_header):
        raise ValueError("selected columns must appear in schema headers")
    issues = []
    count = 0
    with delimited_text(path) as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        header = next(reader, [])
        if not header or "" in header or len(set(header)) != len(header):
            raise ValueError("CSV header is empty or has blank or duplicate names")
        if expected_header is not None and header != expected_header:
            return ["CSV header order or column set differs from the fixture"], 0
        positions = {name: index for index, name in enumerate(header)}
        missing = sorted(selected - positions.keys())
        if missing:
            raise ValueError("missing fixture columns: " + ", ".join(missing))
        for count, row in enumerate(reader, 1):
            location = f"data row {count} (ends at line {reader.line_num})"
            if len(row) != len(header):
                issues.append(f"{location}: {len(row)} fields, expected {len(header)}")
            elif count <= len(expected):
                for key, value in expected[count - 1].items():
                    if row[positions[key]] != value:
                        issues.append(f"{location}: value differs in {key!r}")
    if count != len(expected):
        issues.append(f"{count} data rows, expected {len(expected)}")
    return issues, count


def projection_fixture(source, delimiter, drop):
    """Build expectations from a capture made before the columns were removed."""
    try:
        with delimited_text(source) as stream:
            rows = csv.reader(stream, delimiter=delimiter, strict=True)
            header = next(rows, [])
            if not header or any(not name.strip() for name in header) or len(set(header)) != len(header):
                raise ValueError("projection source needs unique nonblank header names")
            names = set(drop)
            if len(names) != len(drop) or not names <= set(header):
                raise ValueError("dropped columns must be distinct names in the source")
            keep = [(i, name) for i, name in enumerate(header) if name not in names]
            if not keep:
                raise ValueError("projection must keep at least one column")
            expected = []
            for index, row in enumerate(rows, 1):
                if len(row) != len(header):
                    raise ValueError(f"projection source data row {index} has the wrong width")
                expected.append({name: row[i] for i, name in keep})
    except csv.Error as exc:
        raise ValueError("projection source is not valid CSV") from exc
    return {"headers": [name for _, name in keep], "rows": expected}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("expected", type=Path, help="JSON fixture or pre-removal CSV with --project-drop")
    p.add_argument("--project-drop", action="append", metavar="COLUMN",
                   help="compare remaining columns against the pre-removal CSV; repeatable")
    p.add_argument("--delimiter", default=",")
    args = p.parse_args()
    if len(args.delimiter) != 1 or args.delimiter in '\r\n"':
        p.error("delimiter must be one character other than a newline or quote")
    try:
        expected = (projection_fixture(args.expected, args.delimiter, args.project_drop)
                    if args.project_drop else json.loads(args.expected.read_text(encoding="utf-8-sig")))
        issues, count = inspect(args.csv, args.delimiter, expected)
    except csv.Error as exc:
        print(f"CSV parse error: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Cannot check CSV: {exc}", file=sys.stderr)
        return 2
    if issues:
        print("\n".join(issues), file=sys.stderr)
        return 1
    print(f"Checked {count} data row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
