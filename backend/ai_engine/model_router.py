"""
Model routing configuration for Autonova pipeline.

ALL LLM calls use Groq API exclusively. No other providers are used.

| Model                                      | Role                                |
|--------------------------------------------|-------------------------------------|
| qwen/qwen3-32b                            | intent generation + test generation |
| llama-3.3-70b-versatile                   | code refactoring (improvement loop) |
| openai/gpt-oss-120b                       | security analysis                   |
| llama-3.1-8b-instant                      | final refinement + default/fallback |
| meta-llama/llama-4-scout-17b-16e-instruct | documentation generation            |

All calls routed through groq_chat() in llm_client.py
"""

MODEL_INTENT   = "qwen/qwen3-32b"
MODEL_TEST     = "qwen/qwen3-32b"
MODEL_REFACTOR = "llama-3.3-70b-versatile"
MODEL_SECURITY = "openai/gpt-oss-120b"
MODEL_FINAL    = "llama-3.1-8b-instant"
MODEL_DOCS     = "meta-llama/llama-4-scout-17b-16e-instruct"
MODEL_DEFAULT  = "llama-3.1-8b-instant"


def get_model(task: str) -> str:
    """Get the appropriate Groq model for a given task type.

    All models are served via Groq API. No other providers.
    """
    return {
        "intent":   MODEL_INTENT,
        "test":     MODEL_TEST,
        "refactor": MODEL_REFACTOR,
        "security": MODEL_SECURITY,
        "final":    MODEL_FINAL,
        "docs":     MODEL_DOCS,
    }.get(task, MODEL_DEFAULT)


def get_default_model() -> str:
    """Return the default model for general-purpose calls."""
    return MODEL_DEFAULT
