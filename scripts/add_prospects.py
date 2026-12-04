#!/usr/bin/env python3
"""Add prospect rows to results/prospects.csv with newest rows at the top."""

from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

HEADER = [
    "Company",
    "Date",
    "Region",
    "Website",
    "Person_Name",
    "Designation",
    "Department",
    "Email",
    "Status",
    "Catch_All",
    "Source_URL",
]

GENERIC_PREFIXES = {
    "info",
    "sales",
    "marketing",
    "investors",
    "investor",
    "support",
    "contact",
    "admin",
    "office",
    "hr",
    "careers",
    "media",
    "pr",
    "press",
    "help",
    "enquiry",
    "enquiries",
    "noreply",
    "mail",
    "hello",
    "corpcomm",
    "communication",
}
GENERIC_NAMES = {"", "—", "-", "general"}
MAX_NEW_ROWS = 5

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "results" / "prospects.csv"


def _clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _key(row: dict) -> tuple[str, str]:
    return (_clean(row.get("Company")).lower(), _clean(row.get("Email")).lower())


def _normalize(row: dict, today: str) -> dict:
    normalized = {col: _clean(row.get(col)) for col in HEADER}
    if not normalized["Date"]:
        normalized["Date"] = today
    return normalized


def _email_prefix(row: dict) -> str:
    email = _clean(row.get("Email")).lower()
    return email.split("@", 1)[0] if "@" in email else email


def _is_generic(row: dict) -> bool:
    """Return True for role-based inboxes and non-person rows."""
    if _clean(row.get("Status")).lower() == "corporate general":
        return True
    if _clean(row.get("Person_Name")).lower() in GENERIC_NAMES:
        return True
    return _email_prefix(row) in GENERIC_PREFIXES


def _read_existing(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python scripts/add_prospects.py <path-to-json>", file=sys.stderr)
        return 2

    json_path = Path(argv[1])
    try:
        with json_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read JSON file: {exc}", file=sys.stderr)
        return 1

    if not isinstance(payload, list):
        print("JSON file must contain a list of row objects.", file=sys.stderr)
        return 1

    today = date.today().isoformat()

    new_rows: list[dict] = []
    seen_new: set[tuple[str, str]] = set()
    for item in payload:
        if not isinstance(item, dict):
            continue
        row = _normalize(item, today)
        if _is_generic(row):
            continue
        key = _key(row)
        if key in seen_new:
            continue
        seen_new.add(key)
        new_rows.append(row)

    new_rows = new_rows[:MAX_NEW_ROWS]

    old_rows = _read_existing(CSV_PATH)

    kept_old: list[dict] = []
    seen_old: set[tuple[str, str]] = set()
    for row in old_rows:
        if _is_generic(row):
            continue
        key = _key(row)
        if key in seen_new or key in seen_old:
            continue
        seen_old.add(key)
        kept_old.append({col: _clean(row.get(col)) for col in HEADER})

    combined = new_rows + kept_old

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(combined)

    print(
        f"Added {len(new_rows)} new rows; "
        f"{len(combined)} total rows in {CSV_PATH.as_posix()}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
