"""Check selected CSV columns against exact JSON fixture values."""
import argparse
import csv
import json
import sys
from pathlib import Path


def inspect(path, delimiter, expected):
    if (not isinstance(expected, list) or not expected or
        any(not isinstance(row, dict) or not row or
            not all(isinstance(value, str) for value in row.values())
            for row in expected)):
        raise ValueError("fixture must be a nonempty array of nonempty objects with string values")
    issues = []
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        header = next(reader, [])
        if not header or "" in header or len(set(header)) != len(header):
            raise ValueError("CSV header is empty or has blank or duplicate names")
        positions = {name: index for index, name in enumerate(header)}
        missing = sorted({key for row in expected for key in row} - positions.keys())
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("expected", type=Path)
    p.add_argument("--delimiter", default=",")
    args = p.parse_args()
    if len(args.delimiter) != 1 or args.delimiter in '\r\n"':
        p.error("delimiter must be one character other than a newline or quote")
    try:
        expected = json.loads(args.expected.read_text(encoding="utf-8-sig"))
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
