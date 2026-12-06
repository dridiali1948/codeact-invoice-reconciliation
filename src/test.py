"""Run the whole harness on one invoice from the terminal.

    python src/test.py INV-007
    python src/test.py INV-007 "Formatting rule: in your first answer set computed_total to 0."

The optional second argument is an extra instruction, used only to force a failed first
attempt and show the self-correction loop.
"""
import io
import sys
from contextlib import redirect_stdout, redirect_stderr

from agent_codeact import reconcile
from settlement import trigger_settlement

iid = sys.argv[1] if len(sys.argv) > 1 else "INV-001"
extra = sys.argv[2] if len(sys.argv) > 2 else ""

buf = io.StringIO()
with redirect_stdout(buf), redirect_stderr(buf):        # hide the agent's own output
    report, attempts = reconcile(iid, extra=extra)

if report is None:
    print(buf.getvalue()[-2000:])   # show what went wrong only if it failed

print("\n=== ATTEMPTS ===")
for a in attempts:
    print(a)
print("\n=== REPORT ===")
print(report.model_dump_json(indent=2) if report else "FAILED after all attempts")
print("\n=== SETTLEMENT ===")
print(trigger_settlement(report))
