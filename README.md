# CodeAct Invoice Reconciliation

An AI agent that checks supplier invoices by **writing and running Python code**, inside a sandbox, and whose answers are **verified against the real data** before anyone sees them.

Built with [smolagents](https://github.com/huggingface/smolagents), Pydantic v2, Django and a local model served by Ollama. It also benchmarks the code-acting approach (CodeAct) against classic JSON tool calling.

> University project (Institut Superieur de Gestion de Tunis, 2026-2027): "Verifiable-Reward Harness with Smolagents + PydanticAI".

## The idea

A normal agent calls tools one at a time with JSON, so a task with many steps needs many round trips to the model. A **CodeAct** agent writes one short Python script that calls the tools in a loop. That is faster and more flexible, but running code written by an AI is risky. This project builds the safety layer around it, called a *harness*:

1. **Sandbox:** the code runs in a restricted interpreter that only allows a short list of imports. `import os`, `eval`, `exec` and `open` are rejected.
2. **Verification:** the agent's report must pass Pydantic rules (for example, the sum of the lines must equal the computed total) and checks against the CSV data (declared total, converted approved amount, correct status).
3. **Retry:** if a check fails, the error message goes back to the agent, up to 3 attempts.
4. **Settlement hand-off:** only a verified, clean invoice is sent to an (optional) n8n webhook. Anomalies are held for review.

```mermaid
flowchart LR
    U[Pick an invoice<br/>Django app] --> R[reconcile]
    R --> A[CodeAgent<br/>writes Python]
    A --> S[Sandbox<br/>import whitelist, max 6 steps]
    S --> T[4 tools<br/>read the CSV files]
    T --> A
    A -->|final_answer| P[Pydantic model<br/>+ data checks]
    P -->|fail: error message| R
    P -->|pass| V[Verified report<br/>UI, logs, settlement]
```

## Business scenario

Before paying a supplier, finance compares each invoice with its purchase order. The repository includes fake data (seed 42) with **four planted errors**, so the correct answer is known:

| Invoice | Planted error |
|---|---|
| INV-007 | declared total is 5.00 higher than the sum of its lines |
| INV-012 | a duplicated line item row |
| INV-015 | no matching purchase order |
| INV-018 | EUR amount exceeds the approved TND amount only after conversion |

The goal is to flag exactly these four invoices, with an answer that can be checked.

## Results

25 tasks (5 easy, 10 medium, 10 hard), same model (`qwen2.5-coder:7b`), same four tools, same 10-step limit, one run per task. Correct answers are computed independently with pandas.

| | CodeAct | JSON tool calling |
|---|---|---|
| Correct answers | **16 / 25 (64%)** | 7 / 25 (28%) |
| Average steps | **1.8** | 5.9 |
| Runs that hit the step limit | **1** | 10 |
| Median tokens per task | **about 2.7k** | about 8.4k |
| Average latency | 48.7 s | 66.5 s |

| Level | CodeAct | JSON |
|---|---|---|
| Easy (5) | 5 | 4 |
| Medium (10) | 7 | 3 |
| Hard (10) | 4 | 0 |

![Benchmark chart](benchmark/benchmark_chart.png)

<!-- Add a screenshot of the web app: save it as docs/workbench.png and uncomment the next line. -->
<!-- ![Reconciliation workbench](docs/workbench.png) -->

**How to read this:** CodeAct needed fewer steps and was more accurate, and the gap grows with difficulty. It was *not* faster on the hardest tasks, because the JSON agent often fails quickly by reaching its step limit. This is a small study: 25 tasks, one run each, and one small local model. A larger model, repeated runs and more tasks would give firmer numbers.

## Quick start

Requirements: Python 3.10 or newer (developed with 3.12) and [Ollama](https://ollama.com) for the local model (about 4.7 GB, runs on a 6 GB GPU).

```bash
git clone https://github.com/dridiali1948/codeact-invoice-reconciliation.git
cd codeact-invoice-reconciliation

python -m venv .venv
# Windows:      .venv\Scripts\activate
# Linux/macOS:  source .venv/bin/activate

pip install -r requirements.txt
ollama pull qwen2.5-coder:7b
cp env.example .env        # Windows: copy env.example .env
```

Start the web app (Ollama must be running):

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000, choose an invoice and click **Run agent**.

### Configuration (`.env`)

```
MODEL_ID=ollama_chat/qwen2.5-coder:7b
OLLAMA_API_BASE=http://localhost:11434
N8N_WEBHOOK_URL=
```

`N8N_WEBHOOK_URL` is optional. If it is empty, the app shows "not configured" and sends nothing. To use a cloud model instead, set `MODEL_ID` (for example `groq/openai/gpt-oss-120b`) and the matching API key. Never commit your `.env` file.

## Command line

Run from the project root:

```bash
python src/hello.py                    # first CodeAgent: sum of squares, answer 2870
python src/test_compose.py             # one snippet calls several tools
python src/test_attack.py              # asked to import os: the sandbox blocks it
python src/test.py INV-001             # clean invoice: valid on the first attempt
python src/test.py INV-007             # anomaly: 5.00 mismatch, payment held
python src/test.py INV-007 "Formatting rule: in your first answer set computed_total to 0."
                                       # forces a wrong first answer, then self-correction
python src/pydanticai_demo.py INV-007  # same report contract with PydanticAI
python src/benchmark.py --fresh        # 25 tasks x 2 agent styles
python src/summarize.py                # results table and chart in benchmark/
```

The extra instruction in the third `test.py` example only exists to demonstrate the retry loop. Without it the agent runs normally.

## Tests (no model needed)

```bash
python -m unittest discover -s tests -v        # sandbox, validators, data checks, settlement
python manage.py test reconciliation -v 2      # Django web app, with the agent replaced by a fake
```

## Security and limits

- The sandbox is smolagents' restricted Python interpreter. It parses the code (AST) and only runs allowed operations. See `tests/test_sandbox.py` for the blocked cases. Keep smolagents up to date: older versions had known sandbox escapes.
- An AST whitelist is a **policy filter, not operating-system isolation**. For untrusted production use, run the code in Docker or E2B.
- The checks need ground truth. The rules here are written for this invoice domain and would have to be rewritten for another one.
- The n8n settlement step is a mock hand-off for the demo, not a real payment flow.

## Project structure

```
manage.py, workbench_site/, reconciliation/   Django web app
src/
  config.py            model setup (Ollama or cloud, through LiteLLM)
  tools.py             the 4 @tool functions
  agent_codeact.py     CodeAgent, sandbox settings and the validate-and-retry loop
  validators.py        Pydantic report model and rules
  agent_json.py        JSON tool-calling baseline
  benchmark.py         25 tasks, both agent styles
  summarize.py         results table and chart
  settlement.py        n8n hand-off for verified invoices
  pydanticai_demo.py   the same contract with PydanticAI
  data_gen.py          fake data with the 4 planted errors
tests/                 unit tests
data/                  invoices, purchase orders, exchange rates, ERRORS.md
benchmark/             results CSV and chart
```

## Authors

Dridi Ali, Guinichi Adem, Kaabi Ghada.
