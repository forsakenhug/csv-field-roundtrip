"""Check that selected CSV cells survive a CSV-to-Sphinx-Needs import as text."""
import argparse
import csv
import json
import sys
from pathlib import Path


def duplicates_rejected(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in JSON")
        result[key] = value
    return result


def check(source, document, version, id_column, prefix, columns):
    versions = document.get("versions") if isinstance(document, dict) else None
    record = versions.get(version) if isinstance(versions, dict) else None
    needs = record.get("needs") if isinstance(record, dict) else None
    if not isinstance(needs, dict):
        raise ValueError("selected version does not contain a needs object")
    if len(set(columns.values())) != len(columns):
        raise ValueError("selected CSV columns must map to distinct JSON fields")
    reader = csv.reader(source, strict=True)
    header = next(reader, [])
    if not header or any(not name.strip() for name in header) or len(set(header)) != len(header):
        raise ValueError("CSV header must have unique nonblank names")
    if not {id_column, *columns} <= set(header):
        raise ValueError("CSV is missing the ID column or a selected text column")
    positions = {name: header.index(name) for name in [id_column, *columns]}
    seen, issues = set(), []
    for index, row in enumerate(reader, 1):
        if len(row) != len(header):
            raise ValueError(f"CSV data row {index} has the wrong number of fields")
        raw_id = row[positions[id_column]]
        if not raw_id.strip() or raw_id in seen:
            raise ValueError(f"CSV data row {index} has a blank or duplicate ID")
        seen.add(raw_id)
        need = needs.get(prefix + raw_id)
        if not isinstance(need, dict):
            issues.append(f"CSV data row {index}: matching need missing or invalid")
            continue
        for ordinal, (column, field) in enumerate(columns.items(), 1):
            place = f"CSV data row {index}, selected field {ordinal}"
            if field not in need:
                issues.append(f"{place}: missing")
            elif not isinstance(need[field], str):
                issues.append(f"{place}: expected text, got {type(need[field]).__name__}")
            elif need[field] != row[positions[column]]:
                issues.append(f"{place}: text differs")
    return len(seen), issues


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("needs_json", type=Path)
    p.add_argument("--version", required=True, help="exact version key in needs.json")
    p.add_argument("--id-column", default="id")
    p.add_argument("--id-prefix", default="")
    p.add_argument("--text", action="append", required=True, metavar="COLUMN=FIELD")
    p.add_argument("--delimiter", default=",")
    args = p.parse_args()
    if len(args.delimiter) != 1 or args.delimiter in '\r\n"':
        p.error("invalid CSV delimiter")
    columns = {}
    for mapping in args.text:
        column, separator, field = mapping.partition("=")
        if not separator or not column.strip() or not field.strip() or column in columns:
            p.error("each --text requires a distinct COLUMN=FIELD pair")
        columns[column] = field
    try:
        with args.needs_json.open(encoding="utf-8-sig") as stream:
            document = json.load(stream, object_pairs_hook=duplicates_rejected)
        with args.csv.open(encoding="utf-8-sig", newline="") as source:
            count, issues = check(source, document, args.version, args.id_column, args.id_prefix, columns)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Cannot check import: {exc}", file=sys.stderr)
        return 2
    if issues:
        print("\n".join(issues), file=sys.stderr)
        return 1
    print(f"Checked {count} imported need(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
