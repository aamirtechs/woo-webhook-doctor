"""Tests for woo-webhook-doctor."""

import io
import json
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from woo_webhook_doctor import (
    InputError,
    audit_deliveries,
    load_deliveries,
    load_orders_file,
    main,
)

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples" / "sample.csv"
CLEAN = ROOT / "examples" / "clean.csv"
WARNINGS_ONLY = ROOT / "examples" / "warnings-only.csv"
ORDERS = ROOT / "examples" / "orders.txt"
REF = date(2026, 12, 2)

HEADER = ("Webhook ID,Topic,Delivery URL,Order ID,Delivery Date,"
          "HTTP Response Code,Duration Seconds,Failure Count,"
          "Webhook Status\n")


def csv_text(rows):
    return HEADER + "".join(rows)


def one_delivery(webhook="wh_1", topic="order.created",
                 url="https://hooks.example.com/orders",
                 order="5001", day="2026-12-01", code="200",
                 duration="1.0", failures="0", status="active"):
    return (f"{webhook},{topic},{url},{order},{day} 10:00:00,{code},"
            f"{duration},{failures},{status}\n")


def audit(text, ref=REF, **kwargs):
    return audit_deliveries(load_deliveries(text), ref, **kwargs)


def checks(findings):
    return [(f.check, f.severity) for f in findings]


class TestLoading(unittest.TestCase):
    def test_nonfinite_duration(self):
        for raw in ("NaN", "inf", "-Infinity", "1e999"):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(InputError, "duration_seconds"):
                    load_deliveries(csv_text([one_delivery(duration=raw)]))

    def test_loads_sample_rows(self):
        deliveries = load_deliveries(SAMPLE.read_text())
        self.assertEqual(len(deliveries), 10)
        self.assertEqual(deliveries[0].webhook_id, "wh_1")
        self.assertEqual(deliveries[0].response_code, 200)
        self.assertEqual(deliveries[4].response_code, 0)
        self.assertEqual(deliveries[4].duration_seconds, 45.0)

    def test_blank_order_id_allowed(self):
        deliveries = load_deliveries(csv_text(
            [one_delivery(order="")]))
        self.assertEqual(deliveries[0].order_id, "")

    def test_missing_required_column(self):
        text = ("Webhook ID,Topic,Delivery URL,Order ID,Delivery Date\n"
                "wh_1,order.created,https://x.example.com,5001,"
                "2026-12-01\n")
        with self.assertRaises(InputError) as ctx:
            load_deliveries(text)
        self.assertIn("response_code", str(ctx.exception))

    def test_missing_webhook_id_row(self):
        with self.assertRaises(InputError):
            load_deliveries(csv_text(
                [one_delivery(webhook="")]))

    def test_bad_date_exits(self):
        with self.assertRaises(InputError) as ctx:
            load_deliveries(csv_text(
                [one_delivery(day="not-a-date")]))
        self.assertIn("5001", str(ctx.exception))

    def test_bad_code_exits(self):
        with self.assertRaises(InputError):
            load_deliveries(csv_text([one_delivery(code="abc")]))

    def test_bad_duration_exits(self):
        with self.assertRaises(InputError):
            load_deliveries(csv_text([one_delivery(duration="abc")]))

    def test_column_aliases(self):
        text = ("ID,Event,Endpoint,Order,Date,Status Code\n"
                "wh_1,order.created,https://x.example.com,5001,"
                "2026-12-01,200\n")
        deliveries = load_deliveries(text)
        self.assertEqual(deliveries[0].webhook_id, "wh_1")
        self.assertEqual(deliveries[0].topic, "order.created")
        self.assertEqual(deliveries[0].response_code, 200)

    def test_defaults_for_optional_columns(self):
        text = ("Webhook ID,Topic,Delivery URL,Order ID,Delivery Date,"
                "HTTP Response Code\n"
                "wh_1,order.created,https://x.example.com,5001,"
                "2026-12-01,200\n")
        deliveries = load_deliveries(text)
        self.assertIsNone(deliveries[0].duration_seconds)
        self.assertEqual(deliveries[0].failure_count, 0)
        self.assertEqual(deliveries[0].webhook_status, "active")

    def test_blank_lines_skipped(self):
        deliveries = load_deliveries(csv_text(
            [one_delivery(), "\n"]))
        self.assertEqual(len(deliveries), 1)

    def test_bom_handled(self):
        text = "\ufeff" + csv_text([one_delivery()])
        deliveries = load_deliveries(text)
        self.assertEqual(len(deliveries), 1)

    def test_date_without_time(self):
        deliveries = load_deliveries(csv_text(
            [one_delivery(day="2026-12-01")]))
        self.assertEqual(deliveries[0].delivery_date,
                         date(2026, 12, 1))


class TestChecks(unittest.TestCase):
    def test_clean_row_has_no_findings(self):
        findings, health = audit(csv_text([one_delivery()]))
        self.assertEqual(findings, [])
        self.assertEqual(health[0]["health"], "healthy")

    def test_5xx_flagged(self):
        for code in ("500", "502", "503", "599"):
            findings, _ = audit(csv_text([one_delivery(code=code)]))
            self.assertEqual(checks(findings),
                             [("delivery 5xx", "error")], code)

    def test_2xx_not_flagged(self):
        for code in ("200", "201", "204"):
            findings, _ = audit(csv_text([one_delivery(code=code)]))
            self.assertEqual(findings, [], code)

    def test_504_is_timeout_not_5xx(self):
        findings, _ = audit(csv_text([one_delivery(code="504")]))
        self.assertEqual(checks(findings),
                         [("delivery timeout", "error")])

    def test_408_is_timeout(self):
        findings, _ = audit(csv_text([one_delivery(code="408")]))
        self.assertEqual(checks(findings),
                         [("delivery timeout", "error")])

    def test_code_zero_is_timeout(self):
        findings, _ = audit(csv_text([one_delivery(code="0")]))
        self.assertEqual(checks(findings),
                         [("delivery timeout", "error")])

    def test_duration_timeout_boundary(self):
        findings, _ = audit(csv_text(
            [one_delivery(duration="30.0")]))
        self.assertEqual(checks(findings),
                         [("delivery timeout", "error")])
        findings, _ = audit(csv_text(
            [one_delivery(duration="29.9")]))
        self.assertEqual(findings, [])

    def test_redirect_301_flagged(self):
        findings, _ = audit(csv_text([one_delivery(code="301")]))
        self.assertEqual(checks(findings),
                         [("redirect logged as success", "error")])

    def test_redirect_302_flagged(self):
        findings, _ = audit(csv_text([one_delivery(code="302")]))
        self.assertEqual(checks(findings),
                         [("redirect logged as success", "error")])

    def test_redirect_307_not_flagged(self):
        findings, _ = audit(csv_text([one_delivery(code="307")]))
        self.assertEqual(findings, [])

    def test_failure_streak_boundary(self):
        findings, _ = audit(csv_text(
            [one_delivery(failures="5")]))
        self.assertEqual(findings, [])
        findings, _ = audit(csv_text(
            [one_delivery(failures="6")]))
        self.assertEqual(checks(findings),
                         [("failure streak", "error")])

    def test_failure_streak_custom_threshold(self):
        findings, _ = audit(csv_text([one_delivery(failures="3")]),
                            fail_streak=3)
        self.assertEqual(findings, [])
        findings, _ = audit(csv_text([one_delivery(failures="4")]),
                            fail_streak=3)
        self.assertEqual(checks(findings),
                         [("failure streak", "error")])

    def test_disabled_webhook_flagged(self):
        findings, health = audit(csv_text(
            [one_delivery(status="disabled", failures="7")]))
        self.assertEqual(checks(findings), [
            ("webhook disabled", "error"),
            ("failure streak", "error")])
        self.assertEqual(health[0]["health"], "disabled")

    def test_disabled_with_zero_failures_still_flagged(self):
        findings, _ = audit(csv_text(
            [one_delivery(status="disabled", failures="0")]))
        self.assertEqual(checks(findings),
                         [("webhook disabled", "error")])

    def test_paused_not_flagged_as_disabled(self):
        findings, _ = audit(csv_text(
            [one_delivery(status="paused")]))
        self.assertEqual(findings, [])

    def test_duplicate_same_order_and_topic(self):
        findings, _ = audit(csv_text(
            [one_delivery(order="5001"),
             one_delivery(order="5001", day="2026-12-01")]))
        self.assertEqual(checks(findings),
                         [("duplicate delivery", "error")])

    def test_same_order_different_topic_not_duplicate(self):
        findings, _ = audit(csv_text(
            [one_delivery(order="5001", topic="order.created"),
             one_delivery(order="5001", topic="order.updated")]))
        self.assertEqual(findings, [])

    def test_same_order_different_webhook_not_duplicate(self):
        findings, _ = audit(csv_text(
            [one_delivery(order="5001", webhook="wh_1"),
             one_delivery(order="5001", webhook="wh_2")]))
        self.assertEqual(findings, [])

    def test_blank_order_id_never_duplicate(self):
        findings, _ = audit(csv_text(
            [one_delivery(order=""),
             one_delivery(order="")]))
        self.assertEqual(findings, [])

    def test_idle_boundary(self):
        findings, _ = audit(csv_text(
            [one_delivery(day="2026-11-02")]), idle_days=30)
        self.assertEqual(findings, [])
        findings, _ = audit(csv_text(
            [one_delivery(day="2026-11-01")]), idle_days=30)
        self.assertEqual(checks(findings),
                         [("idle webhook", "warning")])

    def test_idle_custom_threshold(self):
        findings, _ = audit(csv_text(
            [one_delivery(day="2026-11-17")]), idle_days=14)
        self.assertEqual(checks(findings),
                         [("idle webhook", "warning")])

    def test_idle_only_for_active_webhooks(self):
        findings, _ = audit(csv_text(
            [one_delivery(day="2026-10-01", status="paused")]))
        self.assertEqual(findings, [])
        findings, _ = audit(csv_text(
            [one_delivery(day="2026-10-01", status="disabled")]))
        self.assertEqual(checks(findings),
                         [("webhook disabled", "error")])

    def test_bad_url_flagged(self):
        findings, _ = audit(csv_text(
            [one_delivery(url="not-a-url")]))
        self.assertEqual(checks(findings), [("bad data", "error")])

    def test_blank_url_flagged(self):
        findings, _ = audit(csv_text([one_delivery(url="")]))
        self.assertEqual(checks(findings), [("bad data", "error")])

    def test_negative_duration_flagged(self):
        findings, _ = audit(csv_text(
            [one_delivery(duration="-1.5")]))
        self.assertEqual(checks(findings), [("bad data", "error")])

    def test_negative_failure_count_flagged(self):
        findings, _ = audit(csv_text(
            [one_delivery(failures="-1")]))
        self.assertEqual(checks(findings), [("bad data", "error")])

    def test_unknown_status_flagged(self):
        findings, _ = audit(csv_text(
            [one_delivery(status="broken")]))
        self.assertEqual(checks(findings), [("bad data", "error")])

    def test_code_out_of_range_flagged(self):
        findings, _ = audit(csv_text([one_delivery(code="999")]))
        self.assertEqual(checks(findings), [("bad data", "error")])


class TestOrdersFile(unittest.TestCase):
    def test_missing_orders_flagged(self):
        findings, _ = audit(
            csv_text([one_delivery(order="5001")]),
            expected_orders=["5001", "5009"])
        self.assertEqual(checks(findings),
                         [("order with no delivery", "error")])
        self.assertEqual(findings[0].order_id, "5009")

    def test_all_orders_delivered(self):
        findings, _ = audit(
            csv_text([one_delivery(order="5001")]),
            expected_orders=["5001"])
        self.assertEqual(findings, [])

    def test_load_orders_txt(self):
        self.assertEqual(load_orders_file(str(ORDERS)),
                         [str(n) for n in range(5001, 5011)])

    def test_load_orders_csv(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv",
                                        delete=False) as handle:
            handle.write("Order ID\n5001\n5009\n")
            path = handle.name
        try:
            self.assertEqual(load_orders_file(path),
                             ["5001", "5009"])
        finally:
            Path(path).unlink()


class TestSamples(unittest.TestCase):
    def test_sample_totals_with_orders(self):
        findings, health = audit(
            SAMPLE.read_text(), expected_orders=load_orders_file(
                str(ORDERS)))
        errors = sum(1 for f in findings if f.severity == "error")
        warnings = sum(1 for f in findings
                       if f.severity == "warning")
        self.assertEqual(len(findings), 11)
        self.assertEqual(errors, 10)
        self.assertEqual(warnings, 1)
        self.assertEqual(len(health), 3)
        by_id = {h["webhook_id"]: h for h in health}
        self.assertEqual(by_id["wh_1"]["health"], "degraded")
        self.assertEqual(by_id["wh_2"]["health"], "disabled")
        self.assertEqual(by_id["wh_3"]["health"], "idle")

    def test_sample_totals_without_orders(self):
        findings, _ = audit(SAMPLE.read_text())
        errors = sum(1 for f in findings if f.severity == "error")
        self.assertEqual(len(findings), 9)
        self.assertEqual(errors, 8)

    def test_clean_passes_at_default_now(self):
        findings, _ = audit(CLEAN.read_text())
        self.assertEqual(findings, [])

    def test_warnings_only(self):
        findings, _ = audit(WARNINGS_ONLY.read_text())
        self.assertEqual(checks(findings),
                         [("idle webhook", "warning")])


class TestCLI(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        cmd = [sys.executable,
               str(ROOT / "woo_webhook_doctor.py"), *args]
        result = subprocess.run(cmd, input=stdin, capture_output=True,
                                text=True, cwd=str(ROOT))
        return result

    def test_text_output_sample(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                              "--orders", str(ORDERS))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Deliveries: 10 total across 3 webhook(s)",
                      result.stdout)
        self.assertIn("Findings: 11 (10 errors, 1 warnings)",
                      result.stdout)
        self.assertIn("delivery returned HTTP 500", result.stdout)

    def test_json_output(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                              "--orders", str(ORDERS), "--json")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertEqual(data["total_deliveries"], 10)
        self.assertEqual(data["error_count"], 10)
        self.assertEqual(data["warning_count"], 1)
        self.assertEqual(len(data["webhooks"]), 3)
        self.assertEqual(len(data["findings"]), 11)

    def test_check_fails_on_sample(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                              "--orders", str(ORDERS), "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("CHECK FAILED: 10 error(s), 1 warning(s)",
                      result.stdout)

    def test_check_passes_on_clean(self):
        result = self.run_cli(str(CLEAN), "--check")
        self.assertEqual(result.returncode, 0)
        self.assertIn("CHECK PASSED: no error findings",
                      result.stdout)

    def test_strict_fails_on_warnings_only(self):
        result = self.run_cli(str(WARNINGS_ONLY), "--check", "--strict")
        self.assertEqual(result.returncode, 1)
        self.assertIn("CHECK FAILED: 0 error(s), 1 warning(s)",
                      result.stdout)

    def test_check_passes_on_warnings_only(self):
        result = self.run_cli(str(WARNINGS_ONLY), "--check")
        self.assertEqual(result.returncode, 0)

    def test_fail_streak_flag(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                              "--fail-streak", "7", "--orders",
                              str(ORDERS))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Findings: 9 (8 errors, 1 warnings)",
                      result.stdout)

    def test_idle_days_flag(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                              "--idle-days", "60", "--orders",
                              str(ORDERS))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Findings: 10 (10 errors, 0 warnings)",
                      result.stdout)

    def test_out_writes_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "report.txt")
            result = self.run_cli(str(SAMPLE), "--as-of", "2026-12-02",
                                  "--out", out)
            self.assertEqual(result.returncode, 0)
            self.assertIn(f"Wrote report to {out}", result.stdout)
            self.assertIn("Findings: 9 (8 errors, 1 warnings)",
                          Path(out).read_text())

    def test_stdin(self):
        result = self.run_cli("-", "--as-of", "2026-12-02",
                              stdin=SAMPLE.read_text())
        self.assertEqual(result.returncode, 0)
        self.assertIn("Deliveries: 10 total across 3 webhook(s)",
                      result.stdout)

    def test_module_run(self):
        cmd = [sys.executable, "-m", "woo_webhook_doctor",
               str(SAMPLE), "--as-of", "2026-12-02"]
        result = subprocess.run(cmd, capture_output=True, text=True,
                                cwd=str(ROOT))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Findings: 9 (8 errors, 1 warnings)",
                      result.stdout)

    def test_bad_input_exit_2(self):
        result = self.run_cli(str(ROOT / "examples" / "invalid.csv"),
                              "--as-of", "2026-12-02")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not-a-date", result.stderr)

    def test_missing_file_exit_2(self):
        result = self.run_cli("no-such-file.csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("file not found", result.stderr)

    def test_bad_threshold_exit_2(self):
        result = self.run_cli(str(SAMPLE), "--fail-streak", "-1")
        self.assertEqual(result.returncode, 2)
        result = self.run_cli(str(SAMPLE), "--idle-days", "-1")
        self.assertEqual(result.returncode, 2)

    def test_bad_as_of_exit_2(self):
        result = self.run_cli(str(SAMPLE), "--as-of", "02-12-2026")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
