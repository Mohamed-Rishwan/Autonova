"""
API Key Rotation Manager for Autonova.

Manages multiple Groq API keys with automatic rotation on DAILY limit exhaustion.

Rules:
  - Use ONE key at a time
  - Switch ONLY when a DAILY rate limit is hit (HTTP 429 + TPD message)
  - Do NOT switch keys for per-minute rate limits
  - If all keys exhausted → raise fatal error
  - Thread-safe via asyncio.Lock

Key loading:
  - Reads GROQ_API_KEYS (comma-separated) from environment
  - Falls back to single GROQ_API_KEY if GROQ_API_KEYS is not set
"""

import asyncio
import os
import time
from typing import Callable, List, Optional


# ---------------------------------------------------------------------------
# Daily limit detection patterns
# ---------------------------------------------------------------------------

DAILY_LIMIT_INDICATORS = [
    "daily",
    "tpd",
    "tokens per day",
    "daily quota",
    "daily limit",
    "daily rate limit",
    "requests per day",
]


def is_daily_limit_error(exc: Exception) -> bool:
    """
    Detect if an exception is a DAILY rate limit error.

    Returns True ONLY for daily/TPD limit errors.
    Returns False for per-minute (TPM) rate limits.
    """
    msg = str(exc).lower()

    # Must contain a 429 or rate_limit indicator
    has_rate_signal = "429" in msg or "rate_limit" in msg or "rate limit" in msg

    if not has_rate_signal:
        return False

    # Check for daily-specific keywords
    for indicator in DAILY_LIMIT_INDICATORS:
        if indicator in msg:
            return True

    return False


def is_minute_limit_error(exc: Exception) -> bool:
    """
    Detect if an exception is a per-MINUTE rate limit error (NOT daily).
    """
    msg = str(exc).lower()
    has_rate_signal = "429" in msg or "rate_limit" in msg or "rate limit" in msg

    if not has_rate_signal:
        return False

    # It's a minute limit if it mentions rate limit but NOT daily
    return not is_daily_limit_error(exc)


# ---------------------------------------------------------------------------
# Key Manager
# ---------------------------------------------------------------------------

class GroqKeyManager:
    """
    Manages ordered list of Groq API keys with automatic rotation.

    Usage:
        key_mgr = GroqKeyManager()
        key = key_mgr.get_active_key()    # Get current key
        key_mgr.report_daily_limit()       # Switch to next key on daily limit
    """

    def __init__(self):
        self._keys: List[str] = []
        self._current_index: int = 0
        self._exhausted_keys: set = set()
        self._lock = asyncio.Lock()
        self._loaded = False
        self._rotation_log: list = []  # Track key switches

    def _load_keys(self) -> None:
        """Load API keys from environment. Called once on first use."""
        if self._loaded:
            return

        keys: List[str] = []

        # Primary: GROQ_API_KEYS (comma-separated list)
        multi_keys = os.environ.get("GROQ_API_KEYS", "").strip()
        if multi_keys:
            for k in multi_keys.split(","):
                k = k.strip()
                if k and k != "your-key-here":
                    keys.append(k)

        # Fallback: single GROQ_API_KEY
        if not keys:
            single_key = os.environ.get("GROQ_API_KEY", "").strip()
            if single_key and single_key != "your-key-here":
                keys.append(single_key)

        self._keys = keys
        self._current_index = 0
        self._loaded = True

    @property
    def total_keys(self) -> int:
        """Total number of available keys."""
        self._load_keys()
        return len(self._keys)

    @property
    def active_key_index(self) -> int:
        """Index of the currently active key (1-based for display)."""
        return self._current_index + 1

    @property
    def remaining_keys(self) -> int:
        """Number of keys not yet exhausted."""
        self._load_keys()
        return len(self._keys) - len(self._exhausted_keys)

    def get_active_key(self) -> str:
        """
        Get the current active API key.

        Raises ValueError if no keys are available or all exhausted.
        """
        self._load_keys()

        if not self._keys:
            raise ValueError(
                "No Groq API keys configured. "
                "Set GROQ_API_KEYS (comma-separated) or GROQ_API_KEY in .env"
            )

        if len(self._exhausted_keys) >= len(self._keys):
            raise ValueError(
                f"ALL {len(self._keys)} Groq API keys have been exhausted "
                f"(daily limits reached). Cannot continue. "
                f"Wait for daily reset or add more keys."
            )

        return self._keys[self._current_index]

    async def report_daily_limit(
        self,
        log_fn: Optional[Callable] = None,
        job_id: str = "",
    ) -> str:
        """
        Report that the current key hit its DAILY rate limit.
        Switches to the next available key.

        Returns the new active key.
        Raises ValueError if all keys are exhausted.
        """
        async with self._lock:
            self._load_keys()

            old_index = self._current_index
            old_key_preview = self._keys[old_index][:8] + "..." if self._keys else "none"

            # Mark current key as exhausted
            self._exhausted_keys.add(self._current_index)

            if log_fn and job_id:
                log_fn(
                    job_id,
                    f"[KEY] Key #{old_index + 1} ({old_key_preview}) "
                    f"hit DAILY limit. Rotating..."
                )

            # Find next non-exhausted key
            for offset in range(1, len(self._keys) + 1):
                candidate = (old_index + offset) % len(self._keys)
                if candidate not in self._exhausted_keys:
                    self._current_index = candidate
                    new_key = self._keys[self._current_index]
                    new_preview = new_key[:8] + "..."

                    self._rotation_log.append({
                        "timestamp": time.time(),
                        "from_key": old_index + 1,
                        "to_key": self._current_index + 1,
                        "reason": "daily_limit",
                    })

                    if log_fn and job_id:
                        log_fn(
                            job_id,
                            f"[KEY] Switched to key #{self._current_index + 1} "
                            f"({new_preview}). "
                            f"{self.remaining_keys}/{self.total_keys} keys remaining."
                        )

                    return new_key

            # All keys exhausted
            error_msg = (
                f"ALL {len(self._keys)} Groq API keys exhausted (daily limits). "
                f"Pipeline cannot continue. Wait for daily reset."
            )
            if log_fn and job_id:
                log_fn(job_id, f"[KEY] FATAL: {error_msg}")

            raise ValueError(error_msg)

    def get_status(self) -> dict:
        """Get current key manager status for monitoring."""
        self._load_keys()
        return {
            "total_keys": len(self._keys),
            "active_key_index": self._current_index + 1,
            "exhausted_count": len(self._exhausted_keys),
            "remaining_keys": self.remaining_keys,
            "rotation_history": self._rotation_log[-10:],  # Last 10 rotations
        }

    def reset(self) -> None:
        """Reset all exhaustion tracking (for testing or daily reset)."""
        self._exhausted_keys.clear()
        self._current_index = 0
        self._rotation_log.clear()


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

key_manager = GroqKeyManager()
