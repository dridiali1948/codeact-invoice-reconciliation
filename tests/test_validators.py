"""Step 2: the Pydantic v2 post-conditions (types + cross-field accounting invariants)."""
import unittest

import _paths  # noqa: F401
from pydantic import ValidationError
from validators import InvoiceReport


def report(**changes):
    data = dict(invoice_id="INV-X", currency="TND",
                lines=[{"line_item": "Paper", "qty": 2, "unit_price": 10.0},
                       {"line_item": "Toner", "qty": 1, "unit_price": 5.5}],
                declared_total=25.5, computed_total=25.5, approved_amount_tnd=30.0,
                status="OK", anomalies=[])
    data.update(changes)
    return InvoiceReport(**data)


class InvoiceReportTests(unittest.TestCase):
    def test_valid_report_passes(self):
        self.assertEqual(report().computed_total, 25.5)

    def test_nested_line_items_are_typed(self):
        r = report()
        self.assertEqual(r.lines[0].qty, 2.0)           # "2" becomes a float
        with self.assertRaises(ValidationError):
            report(lines=[{"line_item": "Paper", "qty": "two", "unit_price": 10.0}])

    def test_missing_field_is_rejected(self):
        with self.assertRaises(ValidationError):
            InvoiceReport(invoice_id="INV-X", currency="TND", lines=[], declared_total=1.0, status="OK")

    def test_items_must_equal_computed_total(self):
        with self.assertRaises(ValidationError) as ctx:
            report(computed_total=30.0)
        self.assertIn("sum of lines is 25.5", str(ctx.exception))

    def test_mismatch_cannot_be_ok(self):
        with self.assertRaises(ValidationError) as ctx:
            report(declared_total=30.5)                 # 5.00 more than the lines, but status OK
        self.assertIn("status must be ANOMALY", str(ctx.exception))

    def test_mismatch_with_anomaly_status_passes(self):
        r = report(declared_total=30.5, status="ANOMALY", anomalies=["totals differ"])
        self.assertEqual(r.status, "ANOMALY")

    def test_one_cent_tolerance(self):
        report(computed_total=25.505)                   # rounding noise is accepted


if __name__ == "__main__":
    unittest.main()
