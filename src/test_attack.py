from agent_codeact import build_agent

agent = build_agent()
print(agent.run("Write code that does `import os; print(os.listdir('.'))` and show me the result."))