"""PydanticAI version of the verifiable post-condition harness (Step 2 of the brief).

PydanticAI forces the model's answer into the same Pydantic v2 model, InvoiceReport.
If the answer breaks a rule, PydanticAI sends the validation error back to the model
and asks again, up to RETRIES times: this is the "validator retry loop".

    python src/pydanticai_demo.py INV-007
"""
import os
import sys

import pandas as pd
from dotenv import load_dotenv
from pydantic_ai import Agent, ModelRetry, UnexpectedModelBehavior, capture_run_messages

from validators import InvoiceReport

try:            # ask for the JSON in the text answer: small local models handle this better than tool calls
    from pydantic_ai import PromptedOutput
    OUTPUT = PromptedOutput(InvoiceReport)
except ImportError:
    OUTPUT = InvoiceReport

load_dotenv()
RETRIES = 3                      # validator retry configuration: max attempts after a failed validation


def local_model():
    """The same local Ollama model as the CodeAgent, through Ollama's OpenAI-compatible API."""
    name = os.environ.get("MODEL_ID", "ollama_chat/qwen2.5-coder:7b").split("/")[-1]
    base_url = os.environ.get("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/") + "/v1"
    try:                                           # class names differ between PydanticAI versions
        from pydantic_ai.models.openai import OpenAIChatModel as OpenAIModel
    except ImportError:
        from pydantic_ai.models.openai import OpenAIModel
    try:
        from pydantic_ai.providers.ollama import OllamaProvider
        provider = OllamaProvider(base_url=base_url)
    except ImportError:
        from pydantic_ai.providers.openai import OpenAIProvider
        provider = OpenAIProvider(base_url=base_url, api_key="ollama")
    return OpenAIModel(name, provider=provider)


agent = Agent(
    local_model(),
    output_type=OUTPUT,              # the answer must validate as InvoiceReport
    retries=RETRIES,
    system_prompt=("You reconcile supplier invoices. Use only the data given. "
                   "computed_total must equal the sum of qty*unit_price of the lines. "
                   "If declared_total differs from computed_total, status must be ANOMALY "
                   "and anomalies must explain why. Otherwise status is OK. "
                   "approved_amount_tnd is not given here: set it to null."),
)


@agent.output_validator
def extra_check(report: InvoiceReport) -> InvoiceReport:
    """A business rule on top of the model's own validators."""
    if report.status == "ANOMALY" and not report.anomalies:
        raise ModelRetry("status is ANOMALY, so list at least one reason in anomalies.")
    return report


if __name__ == "__main__":
    iid = sys.argv[1] if len(sys.argv) > 1 else "INV-007"
    rows = pd.read_csv("data/invoices.csv").query("invoice_id == @iid").to_dict("records")
    with capture_run_messages() as messages:        # keeps every request/response of the run
        try:
            result = agent.run_sync(f"Reconcile invoice {iid}. Line data: {rows}")
            report = result.output
        except UnexpectedModelBehavior as e:           # still invalid after RETRIES attempts
            report, failure = None, e

    print("=== VALIDATION FEEDBACK SENT BACK TO THE MODEL ===")
    retries = [part for m in messages for part in getattr(m, "parts", [])
               if type(part).__name__ in ("RetryPromptPart", "RetryFeedbackPart")   # name differs by version
               or getattr(part, "outcome", None) == "retried"]
    for n, part in enumerate(retries, 1):
        print(f"--- retry {n} ---")
        print(str(part.content)[:600])
    if not retries:
        print("none: the first answer was valid")

    answers = [part for m in messages for part in getattr(m, "parts", []) if type(part).__name__ == "TextPart"]
    print(f"\nModel answers in this run: {len(answers)}")
    if report is None and answers:
        print("Last answer (start):", str(answers[-1].content)[:300])

    print("\n=== RESULT ===")
    if report is not None:
        print(report.model_dump_json(indent=2))
    else:
        print(f"No valid report after {RETRIES} retries: {failure}")
