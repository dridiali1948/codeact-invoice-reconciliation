"""The workbench page: pick an invoice, run the harness, show only a verified report.

The view adds no logic of its own: everything (agent, sandbox, Pydantic model, data
checks, retries, logs) happens in reconcile() from src/agent_codeact.py, and the
settlement hand-off to n8n happens in trigger_settlement() from src/settlement.py.
"""
import json
import os

import pandas as pd
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

import agent_codeact
from agent_codeact import reconcile
from settlement import trigger_settlement

TEMPLATE = "reconciliation/index.html"
DEFAULT_MODEL = "ollama_chat/qwen2.5-coder:7b"   # same default as src/config.py


def invoice_ids():
    return sorted(pd.read_csv("data/invoices.csv").invoice_id.unique().tolist())


def money(x):
    return f"{x:,.2f}"


def report_context(report):
    """Turn a validated InvoiceReport into display-ready values for the template."""
    cur = report.currency
    diff = round(report.declared_total - report.computed_total, 2)
    return {
        "status": report.status,
        "declared": f"{money(report.declared_total)} {cur}",
        "computed": f"{money(report.computed_total)} {cur}",
        "difference": f"{money(diff)} {cur}",
        "mismatch": diff != 0,
        "approved": ("No purchase order" if report.approved_amount_tnd is None
                     else f"{money(report.approved_amount_tnd)} TND"),
        "anomalies": report.anomalies,
        "lines": [{
            "item": line.line_item,
            "qty": f"{line.qty:g}",
            "unit_price": money(line.unit_price),
            "total": money(round(line.qty * line.unit_price, 2)),
        } for line in report.lines],
        "raw_json": json.dumps(report.model_dump(), indent=2),
    }


@require_http_methods(["GET", "POST"])
def index(request):
    ids = invoice_ids()
    ctx = {
        "ids": ids,
        "model_id": os.environ.get("MODEL_ID", DEFAULT_MODEL),
        "selected": ids[0] if ids else "",
        "extra": "",
    }
    if request.method == "GET":
        return render(request, TEMPLATE, ctx)

    iid = request.POST.get("invoice_id", "")
    extra = request.POST.get("extra", "").strip()
    ctx.update(selected=iid, extra=extra)
    if iid not in ids:                       # never pass unknown input to the agent
        ctx["error"] = f"Unknown invoice: {iid}"
        return render(request, TEMPLATE, ctx, status=400)

    report, attempts = reconcile(iid, extra=extra)     # the whole harness
    ctx.update(
        ran=True,
        attempts=[{"number": a["attempt"], "ok": a["ok"],
                   "message": a.get("error", "All checks passed")} for a in attempts],
        code_steps=list(agent_codeact.LAST_CODE),
        report=report_context(report) if report is not None else None,
        settlement=trigger_settlement(report),   # n8n only gets verified, clean invoices
    )
    return render(request, TEMPLATE, ctx)
