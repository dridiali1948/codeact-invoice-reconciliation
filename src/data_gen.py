import random
from pathlib import Path
import pandas as pd

random.seed(42)  # fixed seed = identical data on every run

DATA = Path("data")
DATA.mkdir(exist_ok=True)

SUPPLIERS = ["Tunisie Fournitures", "MedTech Supplies", "Atlas Logistics",
             "Sahara Office", "Carthage Industrie", "Nord Packaging"]
ITEMS = ["Paper A4 box", "Printer toner", "Office chair", "Laptop stand",
         "USB cable pack", "Shipping crate", "Safety gloves", "Cleaning kit",
         "Label roll", "Desk lamp"]
RATES = {"TND": 1.0, "EUR": 3.35, "USD": 3.10}  # fake but fixed rates

invoice_rows, po_rows = [], []

for n in range(1, 21):
    iid = f"INV-{n:03d}"
    supplier = random.choice(SUPPLIERS)
    currency = "EUR" if n == 18 else random.choice(["TND", "EUR", "USD"])

    lines = []
    for item in random.sample(ITEMS, random.randint(2, 5)):
        lines.append((item, random.randint(1, 20), round(random.uniform(5, 200), 2)))

    total = round(sum(q * p for _, q, p in lines), 2)
    declared = total

    # Planted error 1: rounding mismatch
    if iid == "INV-007":
        declared = round(total + 5.00, 2)

    # Planted error 2: duplicate line item (declared total stays the original one)
    if iid == "INV-012":
        lines.append(lines[0])

    for item, qty, price in lines:
        invoice_rows.append({"invoice_id": iid, "supplier": supplier, "currency": currency,
                             "line_item": item, "qty": qty, "unit_price": price,
                             "declared_total": declared})

    # Planted error 3: INV-015 has no purchase order
    if iid == "INV-015":
        continue

    if iid == "INV-018":
        # Planted error 4: PO is in TND. The raw EUR total looks smaller than the
        # approved number, but after conversion it exceeds the approved TND amount.
        po_rows.append({"po_id": f"PO-{n:03d}", "invoice_id": iid, "supplier": supplier,
                        "approved_amount": round(total * RATES["EUR"] * 0.9, 2),
                        "currency": "TND"})
    else:
        po_rows.append({"po_id": f"PO-{n:03d}", "invoice_id": iid, "supplier": supplier,
                        "approved_amount": round(total * 1.02, 2), "currency": currency})

pd.DataFrame(invoice_rows).to_csv(DATA / "invoices.csv", index=False)
pd.DataFrame(po_rows).to_csv(DATA / "purchase_orders.csv", index=False)
pd.DataFrame([{"currency": c, "rate_to_tnd": r} for c, r in RATES.items()]).to_csv(
    DATA / "rates.csv", index=False)

(DATA / "ERRORS.md").write_text(
    "# Planted errors (ground truth)\n\n"
    "1. INV-007: declared_total is 5.00 higher than the sum of its lines.\n"
    "2. INV-012: duplicate line item row (the sum of rows also exceeds declared_total).\n"
    "3. INV-015: no matching purchase order.\n"
    "4. INV-018: EUR invoice exceeds the approved TND amount only after conversion.\n",
    encoding="utf-8")

# ---- Check and preview (this output is your S04 screenshot) ----
inv = pd.read_csv(DATA / "invoices.csv")
po = pd.read_csv(DATA / "purchase_orders.csv")
rates = pd.read_csv(DATA / "rates.csv")

inv["line_total"] = inv.qty * inv.unit_price
chk = inv.groupby("invoice_id").agg(computed=("line_total", "sum"),
                                    declared=("declared_total", "first"))
chk["diff"] = (chk.computed - chk.declared).round(2)

print("=== invoices.csv ===");        print(inv.head(10))
print("\n=== purchase_orders.csv ==="); print(po.head(5))
print("\n=== rates.csv ===");          print(rates)
print("\n=== Invoices where computed != declared ===")
print(chk[chk["diff"] != 0])
print(f"\nInvoices: {inv.invoice_id.nunique()}, POs: {len(po)}")