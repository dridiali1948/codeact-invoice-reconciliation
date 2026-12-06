import os
import re
import sys
import time
import pandas as pd

from agent_codeact import build_agent
from agent_json import build_json_agent

OUT = "benchmark/benchmark_results.csv"
MAX_STEPS = 10          # same limit for both styles (fair comparison)
SLEEP_BETWEEN = 1       # seconds between runs (cloud models need more for rate limits)
SUFFIX = " Give a short final answer: only the value (a number, or a list of invoice ids)."

# ---------- ground truth, computed in plain pandas (independent of the LLM) ----------
inv = pd.read_csv("data/invoices.csv")
po = pd.read_csv("data/purchase_orders.csv")
rates = dict(pd.read_csv("data/rates.csv").values)
inv["line_total"] = inv.qty * inv.unit_price
by = inv.groupby("invoice_id").agg(
    currency=("currency", "first"), supplier=("supplier", "first"),
    declared=("declared_total", "first"), computed=("line_total", "sum"), n_lines=("line_item", "count"))
by["computed"] = by.computed.round(2)
by["computed_tnd"] = (by.computed * by.currency.map(rates)).round(2)
pos = po.set_index("invoice_id")
pos["approved_tnd"] = (pos.approved_amount * pos.currency.map(rates)).round(2)

over = sorted(i for i in by.index if i in pos.index and by.loc[i, "computed_tnd"] > pos.loc[i, "approved_tnd"] + 0.005)
no_po = sorted(set(by.index) - set(pos.index))
mismatch = sorted(by.index[(by.declared - by.computed).abs() > 0.01])
top_tnd = by.computed_tnd.idxmax()
n_eur = float((by.currency == "EUR").sum())
n_usd = float((by.currency == "USD").sum())
qty_004 = float(inv[inv.invoice_id == "INV-004"].qty.sum())
priciest_010 = inv[inv.invoice_id == "INV-010"].sort_values("unit_price").line_item.iloc[-1]
supplier_002 = by.loc["INV-002", "supplier"]
same_supplier = sorted(by.index[by.supplier == supplier_002])
dup_ids = sorted(inv[inv.duplicated(["invoice_id", "line_item", "qty", "unit_price"])].invoice_id.unique())
avg_tnd = round(float(by.computed_tnd.mean()), 2)

TASKS = [
    # ---- easy: one tool call, both styles should tie ----
    {"id": "E1", "level": "easy", "prompt": "What is the declared total of INV-003?",
     "expected": float(by.loc["INV-003", "declared"]), "kind": "num"},
    {"id": "E2", "level": "easy", "prompt": "How many line items does INV-005 have?",
     "expected": float(by.loc["INV-005", "n_lines"]), "kind": "num"},
    {"id": "E3", "level": "easy", "prompt": "What is the currency of INV-010?",
     "expected": by.loc["INV-010", "currency"], "kind": "text"},
    {"id": "E4", "level": "easy", "prompt": "Who is the supplier of INV-002?",
     "expected": by.loc["INV-002", "supplier"], "kind": "text"},
    {"id": "E5", "level": "easy", "prompt": "How many invoices exist in total?",
     "expected": float(len(by)), "kind": "num"},
    # ---- medium: a small calculation over a few tool calls ----
    {"id": "M1", "level": "medium", "prompt": "Sum all line items of INV-007 (qty x unit_price).",
     "expected": float(by.loc["INV-007", "computed"]), "kind": "num"},
    {"id": "M2", "level": "medium",
     "prompt": "For INV-007, what is declared_total minus the sum of its line items?",
     "expected": round(float(by.loc["INV-007", "declared"] - by.loc["INV-007", "computed"]), 2), "kind": "num"},
    {"id": "M3", "level": "medium",
     "prompt": "What is the approved purchase order amount of INV-001 converted to TND?",
     "expected": float(pos.loc["INV-001", "approved_tnd"]), "kind": "num"},
    {"id": "M4", "level": "medium",
     "prompt": "What is the sum of the line items of INV-018 converted to TND?",
     "expected": float(by.loc["INV-018", "computed_tnd"]), "kind": "num"},
    {"id": "M5", "level": "medium", "prompt": "How many line items does INV-012 have?",
     "expected": float(by.loc["INV-012", "n_lines"]), "kind": "num"},
    {"id": "M6", "level": "medium", "prompt": "What is the total quantity (sum of qty) of all line items of INV-004?",
     "expected": qty_004, "kind": "num"},
    {"id": "M7", "level": "medium",
     "prompt": "What is the sum of the line items of INV-012 converted to TND?",
     "expected": float(by.loc["INV-012", "computed_tnd"]), "kind": "num"},
    {"id": "M8", "level": "medium",
     "prompt": "What is the approved purchase order amount of INV-018 converted to TND?",
     "expected": float(pos.loc["INV-018", "approved_tnd"]), "kind": "num"},
    {"id": "M9", "level": "medium",
     "prompt": "Which line item of INV-010 has the highest unit_price? Give its name.",
     "expected": priciest_010, "kind": "text"},
    {"id": "M10", "level": "medium",
     "prompt": "For INV-005, what is the approved purchase order amount in TND minus the sum of its line items in TND?",
     "expected": round(float(pos.loc["INV-005", "approved_tnd"] - by.loc["INV-005", "computed_tnd"]), 2), "kind": "num"},
    # ---- hard: loops over many invoices (CodeAct = one snippet, JSON = many round trips) ----
    {"id": "H1", "level": "hard",
     "prompt": "List all invoices whose total (sum of line items) in TND exceeds the approved purchase order amount in TND.",
     "expected": over, "kind": "ids"},
    {"id": "H2", "level": "hard", "prompt": "List all invoices that have no purchase order.",
     "expected": no_po, "kind": "ids"},
    {"id": "H3", "level": "hard",
     "prompt": "List all invoices whose declared_total differs from the sum of their line items by more than 0.01.",
     "expected": mismatch, "kind": "ids"},
    {"id": "H4", "level": "hard",
     "prompt": "Which single invoice has the highest total (sum of line items) when converted to TND?",
     "expected": [top_tnd], "kind": "ids"},
    {"id": "H5", "level": "hard",
     "prompt": "What is the grand total, in TND, of the line items of ALL invoices?",
     "expected": round(float(by.computed_tnd.sum()), 2), "kind": "num"},
    {"id": "H6", "level": "hard", "prompt": "How many invoices are in EUR?",
     "expected": n_eur, "kind": "num"},
    {"id": "H7", "level": "hard", "prompt": "How many invoices are in USD?",
     "expected": n_usd, "kind": "num"},
    {"id": "H8", "level": "hard",
     "prompt": f"List all invoices from the supplier {supplier_002}.",
     "expected": same_supplier, "kind": "ids"},
    {"id": "H9", "level": "hard",
     "prompt": "List all invoices that contain a duplicated line item row (same item, qty and unit_price twice).",
     "expected": dup_ids, "kind": "ids"},
    {"id": "H10", "level": "hard",
     "prompt": "What is the average invoice total (sum of line items) in TND across all invoices?",
     "expected": avg_tnd, "kind": "num"},
]


def check(ans, task):
    text = str(ans)
    if task["kind"] == "text":
        return int(task["expected"].lower() in text.lower())
    if task["kind"] == "ids":
        found = set(re.findall(r"INV-\d+", text))
        return int(found == set(task["expected"]))
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text.replace(",", ""))]
    tol = max(0.05, abs(task["expected"]) * 1e-4)
    return int(any(abs(n - task["expected"]) <= tol for n in nums))


def count_steps(agent):
    try:
        from smolagents.memory import ActionStep
        return sum(isinstance(s, ActionStep) for s in agent.memory.steps)
    except Exception:
        return len(agent.memory.steps)


def count_tokens(agent):
    try:
        return agent.monitor.get_total_token_counts().total_tokens
    except Exception:
        return None


def run_one(builder, task):
    last = None
    for attempt in range(1, 4):                      # retry on API errors (rate limits)
        agent = builder()
        t0 = time.perf_counter()
        try:
            ans = agent.run(task["prompt"] + SUFFIX, max_steps=MAX_STEPS)
            dt = time.perf_counter() - t0
            return {"answer": str(ans)[:200], "correct": check(ans, task), "steps": count_steps(agent),
                    "latency_s": round(dt, 2), "tokens": count_tokens(agent), "error": ""}
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:150]}"
            print(f"   ! error (try {attempt}/3): {last}", flush=True)
            time.sleep(10 * attempt)
    return {"answer": "", "correct": 0, "steps": count_steps(agent), "latency_s": round(time.perf_counter() - t0, 2),
            "tokens": None, "error": last}


if __name__ == "__main__":
    os.makedirs("benchmark", exist_ok=True)
    if "--fresh" in sys.argv and os.path.exists(OUT):
        os.remove(OUT)
    rows = pd.read_csv(OUT).to_dict("records") if os.path.exists(OUT) else []
    done = {(r["task"], r["style"]) for r in rows}
    styles = [("codeact", lambda: build_agent(verbosity=0)), ("json", lambda: build_json_agent(0))]

    for task in TASKS:
        for style, builder in styles:
            if (task["id"], style) in done:
                continue                              # resume: skip runs already saved
            print(f"[{task['id']:>2}] {task['level']:<6} {style:<7} ...", end=" ", flush=True)
            res = run_one(builder, task)
            print(f"correct={res['correct']} steps={res['steps']} {res['latency_s']}s", flush=True)
            rows.append({"task": task["id"], "level": task["level"], "style": style, **res})
            pd.DataFrame(rows).to_csv(OUT, index=False)     # save after EVERY run
            time.sleep(SLEEP_BETWEEN)
    print(f"\nDone. {len(rows)} runs saved to {OUT}")