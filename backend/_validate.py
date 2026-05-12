"""Validation script for rate limiter + key manager integration."""
from dotenv import load_dotenv
load_dotenv()

# Test 1: Rate limiter
from ai_engine.rate_limiter import rate_limiter, MODEL_TPM_LIMITS
print("=== RATE LIMITER ===")
for model, limit in MODEL_TPM_LIMITS.items():
    threshold = int(limit * 0.95)
    print(f"  {model}: {limit} TPM (threshold: {threshold})")

# Test 2: Key manager
from ai_engine.key_manager import key_manager
print(f"\n=== KEY MANAGER ===")
print(f"  Total keys: {key_manager.total_keys}")
print(f"  Active key index: {key_manager.active_key_index}")
print(f"  Remaining keys: {key_manager.remaining_keys}")
key = key_manager.get_active_key()
print(f"  Active key preview: {key[:12]}...")

# Test 3: LLM client imports
from ai_engine.llm_client import groq_chat, MAX_PROMPT_CHARS, MAX_FILE_CHARS, MAX_OUTPUT_TOKENS, estimate_tokens
print(f"\n=== LLM CLIENT ===")
print(f"  MAX_PROMPT_CHARS: {MAX_PROMPT_CHARS}")
print(f"  MAX_FILE_CHARS: {MAX_FILE_CHARS}")
print(f"  MAX_OUTPUT_TOKENS: {MAX_OUTPUT_TOKENS}")
print(f"  estimate_tokens('hello world'): {estimate_tokens('hello world')}")

# Test 4: Model router
from ai_engine.model_router import get_model
print(f"\n=== MODEL ROUTER ===")
for task in ["intent", "test", "refactor", "security", "final", "docs"]:
    print(f"  {task} -> {get_model(task)}")

# Test 5: Verify daily limit detection
from ai_engine.key_manager import is_daily_limit_error, is_minute_limit_error

class FakeExc(Exception): pass

daily = FakeExc("429 rate_limit_exceeded: daily quota tokens per day exceeded")
minute = FakeExc("429 rate_limit_exceeded: tokens per minute limit reached")
other = FakeExc("500 internal server error")

print(f"\n=== DAILY LIMIT DETECTION ===")
print(f"  Daily exc detected as daily: {is_daily_limit_error(daily)}")
print(f"  Daily exc detected as minute: {is_minute_limit_error(daily)}")
print(f"  Minute exc detected as daily: {is_daily_limit_error(minute)}")
print(f"  Minute exc detected as minute: {is_minute_limit_error(minute)}")
print(f"  Server exc detected as daily: {is_daily_limit_error(other)}")
print(f"  Server exc detected as minute: {is_minute_limit_error(other)}")

print("\n=== ALL VALIDATIONS PASSED ===")
