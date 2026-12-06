import ast
import json
import os
import time
from datetime import datetime
from pydantic import ValidationError
from smolagents import CodeAgent
from config import get_model
from tools import load_invoice, load_purchase_order, get_rate_to_tnd, list_invoice_ids
from validators import InvoiceReport

PROMPT = ("Note: load_invoice returns a LIST of line-item dicts (one per line), not a single dict. "
          "Reconcile invoice {iid}. Use the tools to load the invoice, its purchase order and the "
          "exchange rate, and compute the totals in Python code. Write your code inside <code> ... </code> "
          "tags and finish by calling final_answer(report) where report is a Python dict (not a string) "
          "with keys: invoice_id, currency, lines (list of dicts with line_item, qty, unit_price), "
          "declared_total (copied exactly from the invoice data), computed_total (sum of qty*unit_price), "
          "approved_amount_tnd (purchase order amount converted to TND, or None if there is no purchase order), "
          "status ('OK' or 'ANOMALY'), anomalies (list of strings). "
          "Status is ANOMALY only if (a) computed_total differs from declared_total, "
          "(b) a line item row is duplicated, (c) there is no purchase order, or "
          "(d) the invoice total converted to TND is HIGHER than approved_amount_tnd. "
          "An invoice below the approved amount is NOT an anomaly. Otherwise status is 'OK' and anomalies is [].")


def build_agent(verbosity=2):
    return CodeAgent(
        tools=[load_invoice, load_purchase_order, get_rate_to_tnd, list_invoice_ids],
        model=get_model(),
        additional_authorized_imports=["math", "statistics", "json"],
        max_steps=6,
        verbosity_level=verbosity,
    )


def parse_raw(raw):
    """The agent should return a dict; small models sometimes return it as text instead.
    Accept both JSON text and Python-dict text (single quotes, None, True/False)."""
    if isinstance(raw, dict):
        return raw
    text = str(raw).strip()
    start, end = text.find("{"), text.rfind("}")
    body = text[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return ast.literal_eval(body)          # safe: only parses literals, never runs code


def expected_anomalies(iid):
    """Ground truth derived from the CSV data: the reasons why an invoice is an anomaly (empty list = OK)."""
    rows = load_invoice(iid)
    reasons = []
    if not rows:
        return ["invoice not found"]
    computed = round(sum(r["qty"] * r["unit_price"] for r in rows), 2)
    declared = rows[0]["declared_total"]
    if abs(computed - declared) > 0.01:
        reasons.append(f"declared_total {declared} differs from the sum of lines {computed}")
    keys = [(r["line_item"], r["qty"], r["unit_price"]) for r in rows]
    if len(keys) != len(set(keys)):
        reasons.append("a line item row is duplicated")
    po = load_purchase_order(iid)
    if not po:
        reasons.append("no purchase order exists")
    else:
        total_tnd = computed * get_rate_to_tnd(rows[0]["currency"])
        approved_tnd = po["approved_amount"] * get_rate_to_tnd(po["currency"])
        if total_tnd > approved_tnd + 0.005:
            reasons.append("invoice total in TND exceeds the approved purchase order amount")
    return reasons


def check_against_data(report):
    """Compare the report with the real CSV data (the agent cannot fake these)."""
    rows = load_invoice(report.invoice_id)
    if rows:
        true_declared = rows[0]["declared_total"]
        true_computed = round(sum(r["qty"] * r["unit_price"] for r in rows), 2)
        if abs(report.declared_total - true_declared) > 0.01:
            raise ValueError(f"declared_total should be {true_declared} (from the invoice data), "
                             f"got {report.declared_total}")
        if abs(report.computed_total - true_computed) > 0.01:
            raise ValueError(f"computed_total should be {true_computed} (sum of the invoice lines), "
                             f"got {report.computed_total}")

    po = load_purchase_order(report.invoice_id)
    if po:
        expected = round(po["approved_amount"] * get_rate_to_tnd(po["currency"]), 2)
        if report.approved_amount_tnd is None or abs(report.approved_amount_tnd - expected) > 0.01:
            raise ValueError(f"approved_amount_tnd should be {expected} (from the purchase order), "
                             f"got {report.approved_amount_tnd}")

    reasons = expected_anomalies(report.invoice_id)
    expected_status = "ANOMALY" if reasons else "OK"
    if report.status != expected_status:
        if reasons:
            raise ValueError(f"status should be ANOMALY because: {'; '.join(reasons)}. Got {report.status}")
        raise ValueError("status should be OK: totals match, no duplicate rows, a purchase order exists and the "
                         "invoice is within the approved amount. Do not report an anomaly. Got ANOMALY")


def run_agent_safely(agent, prompt, reset, tries=3):
    """Call the agent; if the MODEL call itself fails (rate limit, timeout), print the real error and retry."""
    for k in range(1, tries + 1):
        try:
            return agent.run(prompt, reset=reset)
        except Exception as e:
            print(f"[model/agent error {k}/{tries}] {type(e).__name__}: {str(e)[:400]}")
            time.sleep(10 * k)
    return None


LAST_CODE = []     # code blocks written by the agent in the last reconcile() call (shown by the UI)


def collect_code(agent):
    out = []
    try:
        for step in agent.memory.steps:
            code = getattr(step, "code_action", None)
            if code:
                out.append(code)
    except Exception:
        pass
    return out


def _finish(iid, agent, attempts, report):
    """Remember the generated code for the UI and write one JSON log file per run into logs/."""
    global LAST_CODE
    LAST_CODE = collect_code(agent)
    try:
        os.makedirs("logs", exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        with open(f"logs/{iid}_{stamp}.json", "w", encoding="utf-8") as f:
            json.dump({"invoice_id": iid, "attempts": attempts, "code_steps": LAST_CODE,
                       "report": report.model_dump() if report else None}, f, indent=2, default=str)
    except Exception:
        pass
    return report, attempts


def reconcile(iid, max_attempts=3, extra=""):
    agent = build_agent(verbosity=0)
    prompt = PROMPT.format(iid=iid) + (" " + extra if extra else "")
    attempts = []
    for n in range(1, max_attempts + 1):
        raw = run_agent_safely(agent, prompt, reset=(n == 1))
        if raw is None:
            attempts.append({"attempt": n, "ok": False, "error": "agent run crashed (see error above)"})
            break
        try:
            report = InvoiceReport.model_validate(parse_raw(raw))
            check_against_data(report)
            attempts.append({"attempt": n, "ok": True})
            return _finish(iid, agent, attempts, report)
        except (ValidationError, ValueError, TypeError, SyntaxError) as e:
            attempts.append({"attempt": n, "ok": False, "error": str(e)})
            prompt = (f"Your last report for invoice {iid} failed validation:\n{e}\n"
                      "Fix it: write Python code inside <code> ... </code> tags that uses the tools again "
                      "if needed, and finish by calling final_answer(report) with the corrected report as a "
                      "Python dict with the same keys as before.")
    return _finish(iid, agent, attempts, None)