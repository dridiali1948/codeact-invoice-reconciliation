import pandas as pd
from smolagents import tool


@tool
def load_invoice(invoice_id: str) -> list:
    """Return all line items of one invoice as a LIST of dicts (one dict per line item, never a single dict).
    Every dict has exactly these keys: invoice_id, supplier, currency, line_item, qty, unit_price, declared_total.
    The line amount is qty * unit_price. declared_total is the total the supplier wrote on the invoice
    and is repeated identically in every dict of the same invoice.

    Args:
        invoice_id: The invoice identifier, for example INV-007.
    """
    df = pd.read_csv("data/invoices.csv")
    return df[df.invoice_id == invoice_id].to_dict("records")


@tool
def load_purchase_order(invoice_id: str) -> dict:
    """Return the approved purchase order of an invoice as ONE dict with keys: po_id, invoice_id, supplier,
    approved_amount, currency. approved_amount is in the purchase order's own currency (not TND).
    Returns an empty dict if the invoice has no purchase order.

    Args:
        invoice_id: The invoice identifier, for example INV-007.
    """
    df = pd.read_csv("data/purchase_orders.csv")
    rows = df[df.invoice_id == invoice_id].to_dict("records")
    return rows[0] if rows else {}


@tool
def get_rate_to_tnd(currency: str) -> float:
    """Return the exchange rate that converts one unit of the currency to TND
    (multiply an amount in that currency by this rate to get TND).

    Args:
        currency: ISO code such as EUR, USD or TND.
    """
    df = pd.read_csv("data/rates.csv")
    return float(df[df.currency == currency].rate_to_tnd.iloc[0])


@tool
def list_invoice_ids() -> list:
    """Return the sorted list of all invoice identifiers, for example ['INV-001', 'INV-002', ...]."""
    return sorted(pd.read_csv("data/invoices.csv").invoice_id.unique().tolist())