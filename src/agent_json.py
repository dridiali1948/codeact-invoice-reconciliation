from smolagents import ToolCallingAgent
from config import get_model
from tools import load_invoice, load_purchase_order, get_rate_to_tnd, list_invoice_ids


def build_json_agent(verbosity=0):
    """Baseline: same model, same tools, but actions are JSON tool calls (no code)."""
    return ToolCallingAgent(
        tools=[load_invoice, load_purchase_order, get_rate_to_tnd, list_invoice_ids],
        model=get_model(),
        max_steps=10,
        verbosity_level=verbosity,
    )