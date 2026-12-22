# Offline conversion duplicates

Before uploading a new CSV, check which lines repeat offline conversions from
your last confirmed delivery. The report separates matching conversions from
reused order IDs. Both files stay on your machine. The checker reads them
without modifying them and uses no network, telemetry or persistent storage.

## Install

Requires Python 3.10 or later. The checker and tests use only the standard library.
Download and unpack this repository, then open a terminal in its root directory.
This tool is not published on PyPI.

```sh
python -m pip install .
```

Without installing, run `python -m offline_conversion_duplicates confirmed.csv new.csv`
from the same directory.

## Try it

Save these two fictional exports as UTF-8 files.

**confirmed.csv**

```csv
Google Click ID,Conversion Name,Conversion Time,Order ID
demo-A,Sale,2026-12-16 10:00:00 UTC,order-1
```

**new.csv**

```csv
Google Click ID,Conversion Name,Conversion Time,Order ID
demo-A,Sale,2026-12-16 11:00:00 MEZ,order-2
demo-B,Sale,2026-12-17 09:00:00Z,order-1
demo-A,Sale,2026-12-16 10:00:00Z,order-1
demo-A,Refund,2026-12-16 10:00:00Z,order-1
```

Pass the confirmed file first.

```sh
offline-conversion-duplicates confirmed.csv new.csv
```

The output is headerless CSV. Each line contains only line numbers from
**new.csv** in two columns. An empty field means that check found no match.

```csv
2,
,3
4,4
```

| New line | Left column · conversion | Right column · order ID |
| --- | --- | --- |
| 2 | Same click, action and instant (11:00 MEZ equals 10:00 UTC) | |
| 3 | | Same order ID and action, even with a different click and time |
| 4 | Same conversion | Same order ID and action |

Line 5 is absent because the action changed. Line numbers start at 1 for the
header and count physical lines, including blank lines. A quoted record that
spans several lines is identified by its first line.

**Exit codes** — `0` means no matches and no output, `1` means matches to review,
and `2` means invalid arguments or input. File errors go to standard error
without file paths or field values. Invalid input produces no partial report.

## Python API

```python
from offline_conversion_duplicates import compare

matches = compare("confirmed.csv", "new.csv")
assert [m.conversion for m in matches if m.conversion] == [2, 4]
assert [m.order_id for m in matches if m.order_id] == [3, 4]
```

The function accepts strings or `pathlib.Path` objects. It returns one
`Match(conversion, order_id)` per matching new record in file order. Each field
is a line number or `None`. Unreadable or invalid files raise `InputError`.

## CSV requirements and limits

- Use UTF-8 (optional BOM), commas or semicolons, and a single header on
  line 1. Both files can have different column orders and separators.
  Extra columns are ignored. Each record must have the header's field count.
- Use one column per field below. Header case is ignored and underscores
  work in place of spaces. Values are case-sensitive after trimming outer
  whitespace. Empty order IDs are ignored.

| Field | Accepted headers |
| --- | --- |
| Click ID | `Google Click ID`, `GCLID`, `Click ID` |
| Action | `Conversion Name`, `Conversion Action`, `Action` |
| Time | `Conversion Time`, `Conversion Date Time`, `Timestamp` |
| Order ID (optional) | `Order ID` |

- Supply a date and time through seconds, e.g. `2026-12-16T10:00:00Z` or
  `2026-12-16 11:00:00+01:00`. Up to six fractional digits are accepted.
  Every timestamp needs an explicit zone. Use `Z`, `UTC`, `MEZ` or `CET`
  (both fixed at +01:00), or a numeric offset like `+0200` for summer time.
  File-level timezone settings and template preambles are unsupported.
- Only the confirmed file supplies comparison keys. Repetitions confined to
  the new file and earlier deliveries are outside this check. The confirmed
  keys and matching line numbers must fit in memory.
- Review matches before uploading. The checker cannot verify acceptance by
  an ad platform and never uploads or deletes rows.

## Related tools

`marketing-attribution-conversion-governance-pack` provides policy and
specification templates for attribution decisions. `late-sdk` provides a client
for marketing APIs, including sending conversion events. This package answers
a narrower question locally using two CSVs and no account credentials.

## Tests

From the source directory, run the synthetic examples and counterexamples with

```sh
python -m unittest discover -s tests -v
```

## Kurz auf Deutsch

Vergleiche die neue CSV vor dem Upload mit der letzten bestätigten Lieferung.
Die bestätigte Datei steht im Aufruf zuerst. Links erscheinen die Zeilennummern
der neuen Datei mit gleicher Klick-ID, Aktion und UTC-Zeit. Rechts stehen die
Zeilennummern mit wiederholter Order-ID je Aktion. Die Daten bleiben lokal.

Nam Tran can help you check for duplicate offline conversions.

[Nam Tran · Tracking-Beratung](https://nam-tran.de/tracking-beratung/) · MIT
