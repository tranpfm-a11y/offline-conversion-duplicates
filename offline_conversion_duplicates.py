"""Compare a new offline conversion CSV with the last confirmed delivery."""

import argparse
import csv
import re
import sys
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple


class Match(NamedTuple):
    """Starting line in the new file for each matching key, otherwise None."""

    conversion: int | None
    order_id: int | None


class InputError(ValueError):
    """An input file could not be read or compared safely."""


class _Row(NamedTuple):
    line: int
    conversion: tuple[str, str, datetime]
    order: tuple[str, str] | None


_COLUMNS = {
    "click": {"google click id", "gclid", "click id"},
    "action": {"conversion name", "conversion action", "action"},
    "time": {"conversion time", "conversion date time", "timestamp"},
    "order": {"order id"},
}
_TIME = re.compile(
    r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?"
    r" ?(Z|UTC|MEZ|CET|[+-]\d{2}:?[0-5]\d)",
    re.ASCII,
)
_OFFSETS = {"Z": "+0000", "UTC": "+0000", "MEZ": "+0100", "CET": "+0100"}


def _utc(value: str) -> datetime:
    match = _TIME.fullmatch(value)
    if not match:
        raise ValueError
    date, time, fraction, zone = match.groups()
    offset = _OFFSETS.get(zone, zone)
    stamp = datetime.strptime(
        f"{date} {time}.{fraction or '0'}{offset}", "%Y-%m-%d %H:%M:%S.%f%z"
    )
    return stamp.astimezone(timezone.utc)


def _header(line: str, source: str) -> tuple[str, int, dict[str, int]]:
    for delimiter in (",", ";"):
        try:
            fields = next(csv.reader([line], delimiter=delimiter, strict=True))
        except csv.Error:
            continue
        indexes = {}
        for index, field in enumerate(fields):
            name = field.strip().lower().replace("_", " ")
            for key, aliases in _COLUMNS.items():
                if name in aliases:
                    if key in indexes:
                        raise InputError(f"{source} line 1: ambiguous columns")
                    indexes[key] = index
        if {"click", "action", "time"} <= indexes.keys():
            return delimiter, len(fields), indexes
    raise InputError(f"{source} line 1: missing or invalid CSV header")


def _rows(path: str | Path, source: str) -> Iterator[_Row]:
    line = 1
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            delimiter, width, columns = _header(stream.readline(), source)
            reader = csv.reader(stream, delimiter=delimiter, strict=True)
            while True:
                # The reader counts physical lines after the header.
                line = reader.line_num + 2
                row = next(reader, None)
                if row is None:
                    return
                if not row:
                    continue
                if len(row) != width:
                    raise InputError(f"{source} line {line}: wrong number of fields")
                click = row[columns["click"]].strip()
                action = row[columns["action"]].strip()
                order = row[columns["order"]].strip() if "order" in columns else ""
                if not click or not action:
                    raise InputError(f"{source} line {line}: missing click ID or action")
                try:
                    instant = _utc(row[columns["time"]].strip())
                except (ValueError, OverflowError):
                    raise InputError(f"{source} line {line}: invalid timestamp or zone") from None
                yield _Row(line, (click, action, instant), (action, order) if order else None)
    except csv.Error:
        raise InputError(f"{source} line {line}: malformed CSV") from None
    except UnicodeDecodeError:
        raise InputError(f"{source}: expected UTF-8") from None
    except OSError:
        raise InputError(f"{source}: cannot read file") from None


def compare(confirmed: str | Path, new: str | Path) -> list[Match]:
    """Return one Match per matching new row, in file order. Raise InputError on bad input."""
    conversions = set()
    orders = set()
    for row in _rows(confirmed, "confirmed"):
        conversions.add(row.conversion)
        if row.order:
            orders.add(row.order)

    matches = []
    for row in _rows(new, "new"):
        conversion = row.line if row.conversion in conversions else None
        order_id = row.line if row.order in orders else None
        if conversion or order_id:
            matches.append(Match(conversion, order_id))
    return matches


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="offline-conversion-duplicates",
        description="Print new line numbers as headerless CSV (conversion,order ID).",
    )
    parser.add_argument("confirmed", help="last confirmed CSV")
    parser.add_argument("new", help="proposed upload CSV")
    args = parser.parse_args()
    try:
        matches = compare(args.confirmed, args.new)
    except InputError as error:
        print(error, file=sys.stderr)
        return 2
    csv.writer(sys.stdout, lineterminator="\n").writerows(matches)
    return int(bool(matches))


if __name__ == "__main__":
    sys.exit(main())
