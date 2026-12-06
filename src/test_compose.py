from agent_codeact import build_agent
agent = build_agent()
print(agent.run("For invoice INV-007, compare the sum of its line items with its declared total and the approved amount in its purchase order, converting currencies to TND."))