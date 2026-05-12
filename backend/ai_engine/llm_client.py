"""
Unified Groq API client — the ONLY LLM provider for Autonova.

All LLM calls across the entire pipeline are routed through groq_chat().
No other API providers are permitted or used.

Features:
  - Per-model token rate limiting (exact TPM enforcement)
  - 95% threshold → automatic 60-second cooldown
  - API key rotation on DAILY limit exhaustion
  - Automatic retry with exponential backoff on 429 / 5xx
  - Qwen 3 thinking-block stripping
  - Async-safe via asyncio locks
"""

import asyncio
import os
import re
import time
from typing import Dict, List, Optional, Tuple

from ai_engine.rate_limiter import rate_limiter
from ai_engine.key_manager import (
    key_manager,
    is_daily_limit_error,
    is_minute_limit_error,
)

# Verify groq is installed at import time so callers get a clear error message
# instead of a cryptic "No module named 'groq'" buried inside a thread.
try:
    import groq as _groq_pkg  # noqa: F401
    _GROQ_AVAILABLE = True
except ImportError:
    _GROQ_AVAILABLE = False

# ---------------------------------------------------------------------------
# Token-budget constants (exported for use by other modules)
# ---------------------------------------------------------------------------

CHARS_PER_TOKEN = 4
MAX_PROMPT_CHARS = 16_000
MAX_FILE_CHARS = 4_000
MAX_OUTPUT_TOKENS = 2_500

# Retry configuration
MAX_RETRIES = 4
RETRY_BASE_DELAY = 5          # seconds — base delay for exponential backoff
RETRY_RATE_LIMIT_DELAY = 60   # seconds — delay when per-minute rate-limited


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def _strip_thinking_blocks(text: str) -> str:
    """Remove Qwen 3 <think>...</think> reasoning blocks from LLM output.

    Qwen 3 models emit chain-of-thought reasoning wrapped in <think> tags.
    If not stripped, this text leaks into generated code and causes syntax errors.
    Handles multiline thinking blocks, multiple occurrences, and unclosed tags.
    """
    # Remove <think>...</think> blocks (greedy across newlines)
    cleaned = re.sub(r"<think>.*?</think>\s*", "", text, flags=re.DOTALL)
    # Also handle unclosed <think> at the start (model sometimes omits closing tag)
    cleaned = re.sub(r"^<think>.*?(?:</think>|$)\s*", "", cleaned, flags=re.DOTALL)
    return cleaned.strip()


def estimate_tokens(text: str) -> int:
    """Estimate token count from character length."""
    return max(1, len(text) // CHARS_PER_TOKEN)


# ---------------------------------------------------------------------------
# Core API call — single entry point for ALL LLM usage
# ---------------------------------------------------------------------------

async def groq_chat(
    messages: List[Dict],
    job_id: str = "",
    log_fn=None,
    max_tokens: int = MAX_OUTPUT_TOKENS,
    temperature: float = 0.2,
    response_format: Optional[Dict] = None,
    model: str = "",
) -> Tuple[str, int]:
    """Make one Groq chat completion call with rate limiting, key rotation, and retry.

    This is the ONLY LLM entry point in the entire Autonova system.
    All pipeline phases call this function — no other API client exists.

    Execution flow for EVERY call:
      1. Check per-model token usage
      2. If usage >= 95% of model's TPM limit → WAIT 60s, RESET, then proceed
      3. Make API call with current active key
      4. If daily limit error → ROTATE key, RETRY same request
      5. If per-minute limit error → WAIT 60s, RESET, RETRY
      6. If server error → exponential backoff RETRY
      7. Record actual token usage to rate limiter

    Args:
        messages:        OpenAI-style message list [{role, content}, ...]
        job_id:          Job identifier for logging
        log_fn:          Logging callback (job_id, msg) -> None
        max_tokens:      Max output tokens
        temperature:     Sampling temperature
        response_format: Optional response format (e.g. {"type": "json_object"})
        model:           Groq model name (falls back to MODEL_DEFAULT)

    Returns:
        (response_text, actual_total_tokens)

    Raises:
        ValueError: If no API keys configured or all exhausted
        Exception:  If all retry attempts fail
    """
    if not _GROQ_AVAILABLE:
        raise ImportError(
            "The 'groq' package is not installed. "
            "Run: pip install -r requirements.txt  (or: pip install groq>=1.0.0)"
        )

    from ai_engine.model_router import get_default_model
    if not model:
        model = get_default_model()

    # ---- Estimate token cost ----
    input_text = "".join(m.get("content", "") for m in messages)
    input_tokens = estimate_tokens(input_text)
    estimated_total = input_tokens + max_tokens

    if log_fn and job_id:
        log_fn(
            job_id,
            f"[RATE] {model}: est {estimated_total} tokens "
            f"(in~{input_tokens}, out~{max_tokens})"
        )

    # ---- Per-model rate limit check (blocks if 95% threshold hit) ----
    await rate_limiter.acquire(
        model=model,
        estimated_tokens=estimated_total,
        log_fn=log_fn,
        job_id=job_id,
    )

    # ---- Retry loop with rate-limit awareness ----
    last_exc: Optional[Exception] = None
    _tokens_settled = False  # True once record_actual() or force_reset() has run

    for attempt in range(1, MAX_RETRIES + 1):
        # Get the current active API key (may change between attempts)
        api_key = key_manager.get_active_key()

        try:
            def _sync_call():
                from groq import Groq
                client = Groq(api_key=api_key)
                kwargs: Dict = dict(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if response_format:
                    kwargs["response_format"] = response_format
                return client.chat.completions.create(**kwargs)

            completion = await asyncio.to_thread(_sync_call)
            response_text = completion.choices[0].message.content or ""

            # Qwen 3: strip <think>...</think> blocks
            response_text = _strip_thinking_blocks(response_text)

            # ---- Record ACTUAL token usage ----
            actual_tokens = (
                completion.usage.total_tokens
                if completion.usage
                else estimated_total
            )
            await rate_limiter.record_actual(model, actual_tokens, estimated_total)
            _tokens_settled = True

            if log_fn and job_id:
                status = await rate_limiter.get_status(model)
                log_fn(
                    job_id,
                    f"[RATE] {model}: actual {actual_tokens} tokens. "
                    f"Window: {status['used']}/{status['limit']} TPM "
                    f"({status['usage_pct']}%)"
                )

            return response_text, actual_tokens

        except Exception as exc:
            last_exc = exc

            # ---- DAILY LIMIT → rotate API key, retry immediately ----
            if is_daily_limit_error(exc):
                if log_fn and job_id:
                    log_fn(
                        job_id,
                        f"[KEY] DAILY limit hit on key "
                        f"#{key_manager.active_key_index}. "
                        f"Rotating to next key..."
                    )
                try:
                    await key_manager.report_daily_limit(
                        log_fn=log_fn, job_id=job_id
                    )
                    # Retry with new key — do NOT count as a retry attempt
                    if log_fn and job_id:
                        log_fn(
                            job_id,
                            f"[KEY] Retrying with key "
                            f"#{key_manager.active_key_index}..."
                        )
                    continue
                except ValueError:
                    # All keys exhausted — fatal
                    raise

            # ---- PER-MINUTE LIMIT → wait 60s, reset, retry ----
            if is_minute_limit_error(exc):
                if log_fn and job_id:
                    log_fn(
                        job_id,
                        f"[RATE] {model}: per-minute rate limit (429). "
                        f"Waiting {RETRY_RATE_LIMIT_DELAY}s before retry "
                        f"{attempt}/{MAX_RETRIES}..."
                    )
                await asyncio.sleep(RETRY_RATE_LIMIT_DELAY)
                await rate_limiter.force_reset(model)
                _tokens_settled = True  # reset clears bucket; no phantom tokens
                continue

            # ---- GENERIC 429 (can't distinguish) → wait + retry ----
            exc_str = str(exc).lower()
            if "429" in exc_str or "rate" in exc_str:
                delay = RETRY_RATE_LIMIT_DELAY
                if log_fn and job_id:
                    log_fn(
                        job_id,
                        f"[RATE] {model}: rate limited (429). "
                        f"Waiting {delay}s before retry "
                        f"{attempt}/{MAX_RETRIES}..."
                    )
                await asyncio.sleep(delay)
                await rate_limiter.force_reset(model)
                _tokens_settled = True
                continue

            # ---- SERVER ERROR (5xx) → exponential backoff ----
            if any(code in exc_str for code in ("500", "502", "503", "server")):
                delay = RETRY_BASE_DELAY * (2 ** (attempt - 1))
                if log_fn and job_id:
                    log_fn(
                        job_id,
                        f"[RATE] {model}: server error. "
                        f"Retrying in {delay}s "
                        f"(attempt {attempt}/{MAX_RETRIES})..."
                    )
                await asyncio.sleep(delay)
                continue

            # ---- NON-RETRYABLE ERROR (e.g. ImportError, bad params) ----
            # Release the tokens we reserved but never actually sent to the API.
            await rate_limiter.release(model, estimated_total)
            _tokens_settled = True
            raise

    # All retries exhausted — release any unreleased reservation
    if not _tokens_settled:
        await rate_limiter.release(model, estimated_total)

    raise last_exc or RuntimeError(
        f"Groq API call failed after {MAX_RETRIES} retries (model: {model})"
    )
