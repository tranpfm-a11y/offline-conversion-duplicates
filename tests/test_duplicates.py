import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from offline_conversion_duplicates import InputError, Match, compare


HEADER = "Google Click ID,Conversion Name,Conversion Time,Order ID\n"
BASE = "demo-A,Sale,2026-12-16 10:00:00+00:00,order-1\n"


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.confirmed = Path(directory.name, "private-confirmed.csv")
        self.new = Path(directory.name, "private-new.csv")
        self.write(self.confirmed, HEADER + BASE)

    @staticmethod
    def write(path, text):
        path.write_text(text, encoding="utf-8", newline="")

    def check_rows(self, rows, expected):
        self.write(self.new, HEADER + rows)
        self.assertEqual(compare(self.confirmed, self.new), expected)

    def cli(self):
        return subprocess.run(
            [sys.executable, "-m", "offline_conversion_duplicates", self.confirmed, self.new],
            capture_output=True, text=True, check=False,
        )

    def test_ten_utc_equals_eleven_mez(self):
        self.write(self.confirmed, HEADER + "demo-A,Sale,2026-12-16 10:00:00 UTC,\n")
        for zone in (" MEZ", "+01:00", "+0100", " CET"):
            with self.subTest(zone=zone):
                self.check_rows(f"demo-A,Sale,2026-12-16 11:00:00{zone},\n", [Match(2, None)])

    def test_each_conversion_component_matters(self):
        self.check_rows(
            "demo-a,Sale,2026-12-16T10:00:00Z,\n"
            "demo-A,sale,2026-12-16T10:00:00Z,\n"
            "demo-A,Sale,2026-12-16T10:00:01Z,\n"
            "demo-A,Sale,2026-12-16T10:00:00+01:00,\n"
            "demo-A,Sale,2026-12-16T10:00:00.000001Z,\n", [],
        )

    def test_offset_crosses_midnight(self):
        self.write(self.confirmed, HEADER + "demo-A,Sale,2026-12-16T00:30:00.1Z,\n")
        self.check_rows("demo-A,Sale,2026-12-15 19:00:00.100000-0530,\n", [Match(2, None)])

    def test_orders_scoped_to_action_and_independent_of_click_and_time(self):
        self.check_rows(
            "demo-B,Refund,2026-12-17T10:00:00Z,order-1\n"
            "demo-B,Sale,2026-12-17T10:00:00Z,order-1\n"
            "demo-A,Sale,2026-12-16T10:00:00Z,order-2\n"
            + BASE, [Match(None, 3), Match(4, None), Match(5, 5)],
        )

    def test_blank_orders_do_not_match(self):
        self.write(self.confirmed, HEADER + "demo-A,Sale,2026-12-16T10:00:00Z,   \n")
        self.check_rows("demo-B,Sale,2026-12-16T10:00:00Z,\n", [])

    def test_only_confirmed_delivery_is_reference(self):
        self.write(self.confirmed, HEADER)
        self.check_rows(BASE * 2, [])

    def test_repeated_reference_rows_do_not_multiply_hits(self):
        self.write(self.confirmed, HEADER + BASE * 2)
        self.check_rows(BASE * 2, [Match(2, 2), Match(3, 3)])

    def test_bom_semicolons_reordered_columns_and_missing_optional_order(self):
        self.write(self.new, "\ufeffconversion_time;ACTION;gclid\r\n"
                             "2026-12-16T10:00:00Z; Sale ;demo-A\r\n")
        self.assertEqual(compare(str(self.confirmed), str(self.new)), [Match(2, None)])

    def test_quoted_fields_blank_lines_and_physical_line_numbers(self):
        self.write(self.confirmed, HEADER + 'demo-A,"Sale, online",2026-12-16T10:00:00Z,\n')
        self.write(self.new, 'click_id,conversion_action,timestamp,note\n'
                             '\n'
                             'demo-A,"Sale, online",2026-12-16T10:00:00Z,"one\ntwo"\n'
                             'demo-A,"Sale, online",2026-12-16T10:00:00Z,last\n')
        self.assertEqual(compare(self.confirmed, self.new), [Match(3, None), Match(5, None)])

    def test_bad_timestamps_are_rejected(self):
        for stamp in ("", "2026-12-16T10:00:00", "2026-02-29 10:00:00Z",
                      "2026-12-16T10:00:00+00:60", "2026-12-16T10:00:00+24:00",
                      "2026-12-16T10:00:00.0000001Z", "0001-01-01T00:00:00+01:00"):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(InputError, "new line 2"):
                self.check_rows(f"demo-A,Sale,{stamp},\n", [])

    def test_bad_header_missing_values_and_broken_csv(self):
        for content in ("", "gclid,action\n", "gclid,click_id,action,timestamp\n",
                        HEADER + BASE.replace("demo-A", ""), HEADER + BASE.replace("Sale", ""),
                        HEADER + "demo-A,Sale\n", HEADER + BASE.strip() + ",extra\n",
                        HEADER + '"unclosed\n'):
            with self.subTest(content=content), self.assertRaises(InputError):
                self.write(self.new, content)
                compare(self.confirmed, self.new)

    def test_cli_separates_keys_and_prints_only_new_line_numbers(self):
        self.write(self.new, HEADER + BASE.replace("order-1", "other")
                   + BASE.replace("demo-A", "demo-B") + BASE)
        result = self.cli()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "2,\n,3\n4,4\n", ""))

    def test_cli_silent_on_no_matches(self):
        self.write(self.new, HEADER + BASE.replace("Sale", "Refund"))
        result = self.cli()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_cli_no_partial_results_or_sensitive_error_details(self):
        self.write(self.new, HEADER + BASE + "private-id,Sale,private-time,private-order\n")
        result = self.cli()
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertEqual(result.stderr, "new line 3: invalid timestamp or zone\n")

    def test_cli_unreadable_inputs(self):
        for content in (None, b"\xff"):
            with self.subTest(content=content):
                if content is not None:
                    self.new.write_bytes(content)
                result = self.cli()
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertTrue(result.stderr.startswith("new:"))
                self.assertNotIn("private", result.stderr)


if __name__ == "__main__":
    unittest.main()
