import os
from dotenv import load_dotenv
from smolagents import LiteLLMModel
import litellm

litellm.suppress_debug_info = True
load_dotenv()


def get_model():
    model_id = os.environ.get("MODEL_ID", "ollama_chat/qwen2.5-coder:7b")   # local model by default
    if model_id.startswith("ollama"):
        # local model: no API key, no rate limits, bigger timeout and context window
        return LiteLLMModel(
            model_id=model_id,
            api_base=os.environ.get("OLLAMA_API_BASE", "http://localhost:11434"),
            num_ctx=8192,
            temperature=0.1,
            timeout=600,
        )
    # cloud model (Groq, Gemini, ...)
    return LiteLLMModel(model_id=model_id, timeout=90, num_retries=1)