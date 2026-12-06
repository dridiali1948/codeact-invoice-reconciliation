"""Settlement step: hand a verified, clean invoice to an n8n workflow.

The brief: invoices are "verified by deterministic Pydantic accounting invariants before
triggering n8n settlement workflows". So this function only sends an invoice when:
  1. reconcile() returned a report (it passed Pydantic and the data checks), and
  2. its status is OK (an ANOMALY is held for a human, never paid automatically).

n8n receives it through a "Webhook" trigger node; its URL goes in .env as N8N_WEBHOOK_URL.
"""
import json
import os
import urllib.request


def build_payload(report):
    """The data n8n needs to pay the invoice."""
    return {
        "invoice_id": report.invoice_id,
        "currency": report.currency,
        "amount": report.computed_total,
        "approved_amount_tnd": report.approved_amount_tnd,
        "status": report.status,
    }


def trigger_settlement(report, url=None, timeout=10):
    """Return {"status": ..., "detail": ...}. Status is one of:
    blocked (no verified report), held (anomaly), not_configured (no webhook URL),
    sent (n8n accepted it) or error (the webhook call failed)."""
    if report is None:
        return {"status": "blocked", "detail": "No verified report: nothing is sent to settlement."}
    if report.status != "OK":
        return {"status": "held", "detail": "Anomaly found: payment held for manual review."}

    url = (url if url is not None else os.environ.get("N8N_WEBHOOK_URL", "")).strip()
    if not url:
        return {"status": "not_configured",
                "detail": "Verified and OK. Set N8N_WEBHOOK_URL in .env to send it to n8n."}

    request = urllib.request.Request(
        url,
        data=json.dumps(build_payload(report)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return {"status": "sent", "detail": f"Sent to n8n (HTTP {response.status})."}
    except Exception as e:  # network error, wrong URL, n8n not running ...
        return {"status": "error", "detail": f"Webhook call failed: {type(e).__name__}: {e}"}
