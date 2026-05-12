"""
Centralized Per-Model Rate Limiter for Autonova.

Enforces STRICT token-per-minute (TPM) limits for each Groq model.
Tracks real-time token usage per 60-second sliding window.

Model Limits:
  - qwen/qwen3-32b                            → 6,000 TPM
  - llama-3.1-8b-instant                       → 6,000 TPM
  - openai/gpt-oss-120b                        → 8,000 TPM
  - llama-3.3-70b-versatile                    → 12,000 TPM
  - meta-llama/llama-4-scout-17b-16e-instruct  → 8,000 TPM

Safety threshold: 95% — triggers a 60-second cooldown.
Thread-safe via asyncio.Lock per model bucket.
"""

import asyncio
import time
from typing import Callable, Optional

# ---------------------------------------------------------------------------
# Per-model TPM limits (EXACT as specified)
# ---------------------------------------------------------------------------

MODEL_TPM_LIMITS: dict[str, int] = {
    "qwen/qwen3-32b":                               6_000,
    "llama-3.1-8b-instant":                          6_000,
    "openai/gpt-oss-120b":                           8_000,
    "llama-3.3-70b-versatile":                      12_000,
    "meta-llama/llama-4-scout-17b-16e-instruct":     8_000,
}

# Fallback limit for any unknown model
DEFAULT_TPM_LIMIT = 6_000

# Safety threshold — trigger cooldown at 95% of limit
SAFETY_THRESHOLD = 0.95

# Cooldown duration in seconds
COOLDOWN_SECONDS = 60


# ---------------------------------------------------------------------------
# Token bucket for a single model
# ---------------------------------------------------------------------------

class _ModelBucket:
    """Track token usage for ONE model within a 60-second window."""

    __slots__ = ("model", "limit", "threshold", "used", "window_start", "lock")

    def __init__(self, model: str, limit: int):
        self.model = model
        self.limit = limit
        self.threshold = int(limit * SAFETY_THRESHOLD)
        self.used: int = 0
        self.window_start: float = time.monotonic()
        self.lock = asyncio.Lock()

    def _maybe_reset(self) -> None:
        """Reset counter if 60 seconds have elapsed."""
        now = time.monotonic()
        if now - self.window_start >= COOLDOWN_SECONDS:
            self.used = 0
            self.window_start = now

    async def acquire(
        self,
        estimated_tokens: int,
        log_fn: Optional[Callable] = None,
        job_id: str = "",
    ) -> None:
        """
        Acquire token budget before making an API call.

        If usage would reach >= 95% of the model's TPM limit:
          1. STOP immediately
          2. WAIT exactly 60 seconds
          3. RESET the counter
          4. RESUME
        """
        async with self.lock:
            self._maybe_reset()

            projected = self.used + estimated_tokens

            if projected >= self.threshold:
                # ---- 95% threshold breached — mandatory cooldown ----
                if log_fn and job_id:
                    log_fn(
                        job_id,
                        f"[RATE] {self.model}: {self.used}/{self.limit} TPM "
                        f"(+{estimated_tokens} would reach {projected}). "
                        f"THRESHOLD {self.threshold} hit → waiting {COOLDOWN_SECONDS}s..."
                    )
                await asyncio.sleep(COOLDOWN_SECONDS)
                self.used = 0
                self.window_start = time.monotonic()

            # Reserve tokens
            self.used += estimated_tokens

            if log_fn and job_id:
                log_fn(
                    job_id,
                    f"[RATE] {self.model}: reserved {estimated_tokens} tokens. "
                    f"Window: {self.used}/{self.limit} TPM"
                )

    def record_actual(self, actual_tokens: int, estimated_tokens: int) -> None:
        """Adjust counter with real usage from API response."""
        diff = actual_tokens - estimated_tokens
        self.used = max(0, self.used + diff)

    def release(self, tokens: int) -> None:
        """Release reserved tokens when an API call fails before reaching the server.
        Called on non-retryable errors (e.g. ImportError, bad params) so phantom
        reservations don't accumulate and trigger unnecessary 60-second cooldowns."""
        self.used = max(0, self.used - tokens)

    def force_reset(self) -> None:
        """Force-reset the window (used after rate-limit errors)."""
        self.used = 0
        self.window_start = time.monotonic()

    @property
    def remaining(self) -> int:
        """Tokens remaining in current window."""
        self._maybe_reset()
        return max(0, self.limit - self.used)

    @property
    def usage_pct(self) -> float:
        """Current usage as a percentage."""
        self._maybe_reset()
        return round((self.used / self.limit) * 100, 1) if self.limit > 0 else 0.0


# ---------------------------------------------------------------------------
# Global rate limiter — manages all model buckets
# ---------------------------------------------------------------------------

class PerModelRateLimiter:
    """
    Centralized rate limiter with per-model token tracking.

    Thread-safe: each model has its own asyncio.Lock.
    Auto-creates buckets on first use.
    """

    def __init__(self):
        self._buckets: dict[str, _ModelBucket] = {}
        self._init_lock = asyncio.Lock()

    def _get_limit(self, model: str) -> int:
        """Look up the TPM limit for a model."""
        if model in MODEL_TPM_LIMITS:
            return MODEL_TPM_LIMITS[model]
        # Partial match (e.g. "llama-3.1-8b-instant" inside a longer name)
        for key, limit in MODEL_TPM_LIMITS.items():
            if key in model or model in key:
                return limit
        return DEFAULT_TPM_LIMIT

    async def _get_bucket(self, model: str) -> _ModelBucket:
        """Get or create a token bucket for the given model."""
        if model not in self._buckets:
            async with self._init_lock:
                if model not in self._buckets:
                    limit = self._get_limit(model)
                    self._buckets[model] = _ModelBucket(model, limit)
        return self._buckets[model]

    async def acquire(
        self,
        model: str,
        estimated_tokens: int,
        log_fn: Optional[Callable] = None,
        job_id: str = "",
    ) -> None:
        """Acquire tokens for a specific model. Blocks if threshold is hit."""
        bucket = await self._get_bucket(model)
        await bucket.acquire(estimated_tokens, log_fn=log_fn, job_id=job_id)

    async def record_actual(
        self, model: str, actual_tokens: int, estimated_tokens: int
    ) -> None:
        """Record actual token usage after API response."""
        bucket = await self._get_bucket(model)
        bucket.record_actual(actual_tokens, estimated_tokens)

    async def release(self, model: str, tokens: int) -> None:
        """Release reserved tokens when the API call never reached the server."""
        bucket = await self._get_bucket(model)
        bucket.release(tokens)

    async def force_reset(self, model: str) -> None:
        """Force-reset a model's window (after rate-limit error)."""
        bucket = await self._get_bucket(model)
        bucket.force_reset()

    async def get_status(self, model: str) -> dict:
        """Get current rate limit status for a model."""
        bucket = await self._get_bucket(model)
        return {
            "model": model,
            "used": bucket.used,
            "limit": bucket.limit,
            "threshold": bucket.threshold,
            "remaining": bucket.remaining,
            "usage_pct": bucket.usage_pct,
        }

    async def get_all_status(self) -> list[dict]:
        """Get rate limit status for all tracked models."""
        return [
            {
                "model": m,
                "used": b.used,
                "limit": b.limit,
                "remaining": b.remaining,
                "usage_pct": b.usage_pct,
            }
            for m, b in sorted(self._buckets.items())
        ]


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

rate_limiter = PerModelRateLimiter()
