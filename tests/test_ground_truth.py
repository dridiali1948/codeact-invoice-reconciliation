"""The data checks of the harness, without any LLM: they must find exactly the 4 planted errors."""
import unittest

import _paths  # noqa: F401
from agent_codeact import check_against_data, expected_anomalies
from tools import get_rate_to_tnd, list_invoice_ids, load_invoice, load_purchase_order
from validators import InvoiceReport

PLANTED = {"INV-007", "INV-012", "INV-015", "INV-018"}     # data/ERRORS.md


def correct_report(iid):
    """Build the report a perfect agent would return, from the CSV data."""
    rows = load_invoice(iid)
    po = load_purchase_order(iid)
    reasons = expected_anomalies(iid)
    return InvoiceReport(
        invoice_id=iid, currency=rows[0]["currency"],
        lines=[{"line_item": r["line_item"], "qty": r["qty"], "unit_price": r["unit_price"]} for r in rows],
        declared_total=rows[0]["declared_total"],
        computed_total=round(sum(r["qty"] * r["unit_price"] for r in rows), 2),
        approved_amount_tnd=round(po["approved_amount"] * get_rate_to_tnd(po["currency"]), 2) if po else None,
        status="ANOMALY" if reasons else "OK", anomalies=reasons)


class GroundTruthTests(unittest.TestCase):
    def test_tools_read_the_data(self):
        self.assertEqual(len(list_invoice_ids()), 20)
        self.assertEqual(load_purchase_order("INV-015"), {})
        self.assertEqual(get_rate_to_tnd("EUR"), 3.35)

    def test_exactly_the_four_planted_errors_are_found(self):
        flagged = {iid for iid in list_invoice_ids() if expected_anomalies(iid)}
        self.assertEqual(flagged, PLANTED)

    def test_each_error_has_the_right_reason(self):
        self.assertIn("differs from the sum of lines", expected_anomalies("INV-007")[0])
        self.assertTrue(any("duplicated" in r for r in expected_anomalies("INV-012")))
        self.assertIn("no purchase order exists", expected_anomalies("INV-015"))
        self.assertTrue(any("exceeds" in r for r in expected_anomalies("INV-018")))

    def test_correct_reports_pass_for_every_invoice(self):
        for iid in list_invoice_ids():
            with self.subTest(iid=iid):
                check_against_data(correct_report(iid))     # must not raise

    def test_wrong_approved_amount_is_caught_with_the_right_value(self):
        r = correct_report("INV-007").model_copy(update={"approved_amount_tnd": None})
        with self.assertRaises(ValueError) as ctx:
            check_against_data(r)
        self.assertIn("approved_amount_tnd should be", str(ctx.exception))

    def test_wrong_status_is_caught(self):
        r = correct_report("INV-015").model_copy(update={"status": "OK", "anomalies": []})
        with self.assertRaises(ValueError) as ctx:
            check_against_data(r)
        self.assertIn("no purchase order exists", str(ctx.exception))

    def test_ok_invoice_cannot_be_flagged(self):
        r = correct_report("INV-001").model_copy(update={"status": "ANOMALY"})
        with self.assertRaises(ValueError):
            check_against_data(r)


if __name__ == "__main__":
    unittest.main()
