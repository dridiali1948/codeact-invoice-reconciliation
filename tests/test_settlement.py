"""The n8n settlement hand-off: only verified, clean invoices are sent. A local fake webhook stands in for n8n."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import _paths  # noqa: F401
from settlement import trigger_settlement
from validators import InvoiceReport

RECEIVED = []


class FakeN8n(BaseHTTPRequestHandler):
    def do_POST(self):
        RECEIVED.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):        # keep the test output clean
        pass


def report(status="OK"):
    return InvoiceReport(invoice_id="INV-001", currency="TND",
                         lines=[{"line_item": "Paper", "qty": 2, "unit_price": 10.0}],
                         declared_total=20.0, computed_total=20.0, approved_amount_tnd=25.0,
                         status=status, anomalies=[] if status == "OK" else ["reason"])


class SettlementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeN8n)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/webhook/settle"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        RECEIVED.clear()

    def test_verified_ok_invoice_is_sent(self):
        result = trigger_settlement(report("OK"), url=self.url)
        self.assertEqual(result["status"], "sent")
        self.assertEqual(RECEIVED, [{"invoice_id": "INV-001", "currency": "TND", "amount": 20.0,
                                     "approved_amount_tnd": 25.0, "status": "OK"}])

    def test_anomaly_is_held_and_not_sent(self):
        self.assertEqual(trigger_settlement(report("ANOMALY"), url=self.url)["status"], "held")
        self.assertEqual(RECEIVED, [])

    def test_no_verified_report_is_blocked(self):
        self.assertEqual(trigger_settlement(None, url=self.url)["status"], "blocked")
        self.assertEqual(RECEIVED, [])

    def test_missing_url_is_reported(self):
        self.assertEqual(trigger_settlement(report("OK"), url="")["status"], "not_configured")

    def test_unreachable_webhook_is_an_error_not_a_crash(self):
        result = trigger_settlement(report("OK"), url="http://127.0.0.1:9/nothing", timeout=2)
        self.assertEqual(result["status"], "error")


if __name__ == "__main__":
    unittest.main()
