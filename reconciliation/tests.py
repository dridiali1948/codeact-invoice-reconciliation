"""Tests for the Django workbench. The agent is replaced by a fake, so no LLM is needed.

Run from the project root:  python manage.py test reconciliation
"""
from unittest.mock import patch

from django.test import TestCase

from validators import InvoiceReport


def anomaly_report():
    # 2 x 10.00 = 20.00 computed, 25.00 declared -> a 5.00 mismatch, like INV-007
    return InvoiceReport(
        invoice_id="INV-007", currency="USD",
        lines=[{"line_item": "Shipping crate", "qty": 2, "unit_price": 10.0}],
        declared_total=25.0, computed_total=20.0, approved_amount_tnd=100.0,
        status="ANOMALY", anomalies=["Computed total differs from declared total"],
    )


class WorkbenchPageTests(TestCase):
    def test_page_lists_the_invoices(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invoice Reconciliation Workbench")
        self.assertContains(response, "INV-007")
        self.assertContains(response, "INV-020")

    @patch("reconciliation.views.reconcile")
    def test_run_shows_the_verified_report(self, fake_reconcile):
        fake_reconcile.return_value = (anomaly_report(), [{"attempt": 1, "ok": True}])
        response = self.client.post("/", {"invoice_id": "INV-007"})
        fake_reconcile.assert_called_once_with("INV-007", extra="")
        self.assertContains(response, "ANOMALY: this invoice does not pass reconciliation")
        self.assertContains(response, "5.00 USD")          # the difference metric
        self.assertContains(response, "100.00 TND")        # approved amount
        self.assertContains(response, "All checks passed")
        self.assertContains(response, "HELD")              # anomalies are never sent to n8n

    @patch("reconciliation.views.reconcile")
    def test_self_correction_attempts_are_listed(self, fake_reconcile):
        fake_reconcile.return_value = (anomaly_report(), [
            {"attempt": 1, "ok": False, "error": "approved_amount_tnd should be 13983.67 (from the purchase order), got None"},
            {"attempt": 2, "ok": True},
        ])
        response = self.client.post("/", {"invoice_id": "INV-007", "extra": "force a failure"})
        fake_reconcile.assert_called_once_with("INV-007", extra="force a failure")
        self.assertContains(response, "Rejected")
        self.assertContains(response, "should be 13983.67")

    @patch("reconciliation.views.reconcile")
    def test_failed_run_shows_no_report(self, fake_reconcile):
        fake_reconcile.return_value = (None, [{"attempt": n, "ok": False, "error": "bad"} for n in (1, 2, 3)])
        response = self.client.post("/", {"invoice_id": "INV-001"})
        self.assertContains(response, "no trustworthy report was produced")
        self.assertNotContains(response, "Raw JSON report")
        self.assertContains(response, "BLOCKED")

    @patch("reconciliation.views.reconcile")
    def test_unknown_invoice_is_rejected_before_the_agent(self, fake_reconcile):
        response = self.client.post("/", {"invoice_id": "INV-999"})
        self.assertEqual(response.status_code, 400)
        fake_reconcile.assert_not_called()
