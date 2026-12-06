from smolagents import CodeAgent
from config import get_model

agent = CodeAgent(
    tools=[],
    model=get_model(),
    additional_authorized_imports=["math"],
    verbosity_level=2,
)
print(agent.run("Compute the sum of the squares of the integers from 1 to 20."))