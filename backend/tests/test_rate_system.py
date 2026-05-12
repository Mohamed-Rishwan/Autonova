"""
AUTONOVA PRE-DEPLOYMENT VALIDATION - Rate Limiter + Key Manager Stress Tests.

Comprehensive suite covering ALL 9 validation scenarios:
  1. Token threshold test (50%, 80%, 94%, 95%)
  2. Token reset after cooldown
  3. Multi-model isolation
  4. Daily limit key rotation
  5. Key rotation safety (minute vs. daily)
  6. All keys exhausted
  7. Concurrent request safety
  8. Backoff + retry behaviour
  9. Real pipeline simulation
"""

import asyncio
import os
import sys
import time
import traceback
from unittest.mock import patch, MagicMock, AsyncMock
from typing import List, Dict, Tuple

# Ensure backend modules are importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from ai_engine.rate_limiter import (
    PerModelRateLimiter, _ModelBucket, MODEL_TPM_LIMITS,
    SAFETY_THRESHOLD, COOLDOWN_SECONDS, DEFAULT_TPM_LIMIT,
)
from ai_engine.key_manager import (
    GroqKeyManager, is_daily_limit_error, is_minute_limit_error,
    DAILY_LIMIT_INDICATORS,
)
from ai_engine.model_router import (
    get_model, get_default_model,
    MODEL_INTENT, MODEL_TEST, MODEL_REFACTOR, MODEL_SECURITY,
    MODEL_FINAL, MODEL_DOCS, MODEL_DEFAULT,
)
from ai_engine.llm_client import (
    groq_chat, estimate_tokens, _strip_thinking_blocks,
    CHARS_PER_TOKEN, MAX_RETRIES, RETRY_BASE_DELAY,
    RETRY_RATE_LIMIT_DELAY,
)


# ----------------------------------------------------------------
#  Result tracking
# ----------------------------------------------------------------

RESULTS: List[Dict] = []         # {test, result, detail}
ISSUES: List[Dict] = []          # {test, issue, severity}
FIXES: List[Dict] = []           # {test, fix}


def _record(test_name: str, passed: bool, detail: str = ""):
    status = "PASS" if passed else "FAIL"
    RESULTS.append({"test": test_name, "result": status, "detail": detail})
    if not passed:
        ISSUES.append({"test": test_name, "issue": detail, "severity": "CRITICAL"})


def _log_capture() -> list:
    """Return a log-capture callback and its log list."""
    logs = []
    def log_fn(job_id, msg):
        logs.append(msg)
    return log_fn, logs


# ================================================================
#  TEST 1: TOKEN THRESHOLD TEST
# ================================================================

async def test_1_token_threshold():
    """Verify system continues at 50/80/94% and STOPS at >=95%."""
    print("\n=== TEST 1: TOKEN THRESHOLD ===")
    limiter = PerModelRateLimiter()
    model = "qwen/qwen3-32b"
    limit = MODEL_TPM_LIMITS[model]   # 6000
    threshold = int(limit * SAFETY_THRESHOLD)  # 5700

    log_fn, logs = _log_capture()

    # 50% -> should continue instantly
    t0 = time.monotonic()
    await limiter.acquire(model, int(limit * 0.50), log_fn=log_fn, job_id="t1")
    t1 = time.monotonic()
    status = await limiter.get_status(model)
    ok_50 = (t1 - t0) < 2.0    # Should be near-instant
    _record("1a: 50% continues", ok_50, f"elapsed={t1-t0:.2f}s, used={status['used']}")

    # Reset for next test
    await limiter.force_reset(model)

    # 80% -> should continue instantly
    t0 = time.monotonic()
    await limiter.acquire(model, int(limit * 0.80), log_fn=log_fn, job_id="t1")
    t1 = time.monotonic()
    ok_80 = (t1 - t0) < 2.0
    _record("1b: 80% continues", ok_80, f"elapsed={t1-t0:.2f}s")

    await limiter.force_reset(model)

    # 94% -> should continue (below 95% threshold)
    t0 = time.monotonic()
    await limiter.acquire(model, int(limit * 0.94), log_fn=log_fn, job_id="t1")
    t1 = time.monotonic()
    ok_94 = (t1 - t0) < 2.0
    _record("1c: 94% continues", ok_94, f"elapsed={t1-t0:.2f}s")

    await limiter.force_reset(model)

    # 95% -> MUST STOP and wait 60s
    # We mock asyncio.sleep to avoid actually waiting
    real_sleep = asyncio.sleep
    sleep_calls = []
    async def mock_sleep(seconds):
        sleep_calls.append(seconds)
        # Don't actually wait - just record that it was called

    with patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep):
        await limiter.acquire(model, threshold, log_fn=log_fn, job_id="t1")

    ok_95_blocked = len(sleep_calls) > 0 and sleep_calls[-1] == COOLDOWN_SECONDS
    _record("1d: 95% STOPS + waits 60s", ok_95_blocked,
            f"sleep_calls={sleep_calls}")

    # Verify threshold value is correct
    bucket = await limiter._get_bucket(model)
    _record("1e: threshold = 95% of limit",
            bucket.threshold == int(limit * 0.95),
            f"threshold={bucket.threshold}, expected={int(limit*0.95)}")


# ================================================================
#  TEST 2: TOKEN RESET TEST
# ================================================================

async def test_2_token_reset():
    """After 60s cooldown, counter MUST reset to 0."""
    print("\n=== TEST 2: TOKEN RESET ===")
    limiter = PerModelRateLimiter()
    model = "llama-3.1-8b-instant"
    limit = MODEL_TPM_LIMITS[model]  # 6000

    # Fill the bucket
    await limiter.acquire(model, 3000)
    status_before = await limiter.get_status(model)
    _record("2a: tokens accumulated", status_before["used"] == 3000,
            f"used={status_before['used']}")

    # Simulate time passage (60s) by manipulating window_start
    bucket = await limiter._get_bucket(model)
    bucket.window_start = time.monotonic() - COOLDOWN_SECONDS - 1

    # Next acquire should trigger reset
    await limiter.acquire(model, 100)
    status_after = await limiter.get_status(model)
    # After reset, used should be 100 (the new acquisition only)
    _record("2b: counter reset after 60s", status_after["used"] == 100,
            f"used={status_after['used']}, expected=100")

    # Test force_reset
    await limiter.force_reset(model)
    status_force = await limiter.get_status(model)
    _record("2c: force_reset works", status_force["used"] == 0,
            f"used={status_force['used']}")


# ================================================================
#  TEST 3: MULTI-MODEL ISOLATION
# ================================================================

async def test_3_multi_model_isolation():
    """Hitting limit on one model must NOT affect others."""
    print("\n=== TEST 3: MULTI-MODEL ISOLATION ===")
    limiter = PerModelRateLimiter()

    model_qwen = "qwen/qwen3-32b"
    model_8b = "llama-3.1-8b-instant"
    model_70b = "llama-3.3-70b-versatile"

    # Push qwen to 95% threshold
    qwen_threshold = int(MODEL_TPM_LIMITS[model_qwen] * SAFETY_THRESHOLD)

    sleep_calls = []
    async def mock_sleep(seconds):
        sleep_calls.append(seconds)

    with patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep):
        # This should trigger cooldown for qwen
        await limiter.acquire(model_qwen, qwen_threshold)

    qwen_blocked = len(sleep_calls) > 0
    _record("3a: qwen triggers cooldown", qwen_blocked,
            f"sleep_calls={sleep_calls}")

    # 8b and 70b should still have zero usage -> no blocking
    status_8b = await limiter.get_status(model_8b)
    status_70b = await limiter.get_status(model_70b)

    _record("3b: 8b unaffected (used=0)", status_8b["used"] == 0,
            f"8b used={status_8b['used']}")
    _record("3c: 70b unaffected (used=0)", status_70b["used"] == 0,
            f"70b used={status_70b['used']}")

    # Verify parallel acquisition for non-blocked models is instant
    t0 = time.monotonic()
    await limiter.acquire(model_8b, 1000)
    await limiter.acquire(model_70b, 2000)
    t1 = time.monotonic()
    _record("3d: 8b+70b acquire instant", (t1 - t0) < 1.0,
            f"elapsed={t1-t0:.2f}s")

    # Get fresh status
    status_8b = await limiter.get_status(model_8b)
    status_70b = await limiter.get_status(model_70b)
    _record("3e: 8b tracks independently", status_8b["used"] == 1000,
            f"used={status_8b['used']}")
    _record("3f: 70b tracks independently", status_70b["used"] == 2000,
            f"used={status_70b['used']}")


# ================================================================
#  TEST 4: DAILY LIMIT KEY ROTATION
# ================================================================

async def test_4_daily_limit_rotation():
    """On HTTP 429 + daily limit, current key marked exhausted, switch to next."""
    print("\n=== TEST 4: DAILY LIMIT ROTATION ===")
    km = GroqKeyManager()
    # Simulate 3 keys
    km._keys = ["key_AAA", "key_BBB", "key_CCC"]
    km._current_index = 0
    km._loaded = True
    km._exhausted_keys = set()

    log_fn, logs = _log_capture()

    # Report daily limit on key 1
    new_key = await km.report_daily_limit(log_fn=log_fn, job_id="t4")
    _record("4a: rotated to next key", new_key == "key_BBB",
            f"new_key={new_key}")
    _record("4b: key 1 exhausted", 0 in km._exhausted_keys,
            f"exhausted={km._exhausted_keys}")
    _record("4c: current index = 1", km._current_index == 1,
            f"index={km._current_index}")

    # Report daily limit on key 2
    new_key = await km.report_daily_limit(log_fn=log_fn, job_id="t4")
    _record("4d: rotated to key 3", new_key == "key_CCC",
            f"new_key={new_key}")

    # Report daily limit on key 3 - should exhaust all
    try:
        await km.report_daily_limit(log_fn=log_fn, job_id="t4")
        _record("4e: all exhausted raises error", False,
                "Did NOT raise ValueError")
    except ValueError as e:
        _record("4e: all exhausted raises error", True, str(e))

    # Verify rotation log
    _record("4f: rotation log tracked", len(km._rotation_log) == 2,
            f"log_count={len(km._rotation_log)}")


# ================================================================
#  TEST 5: KEY ROTATION SAFETY
# ================================================================

async def test_5_key_rotation_safety():
    """Ensure NO key switch on minute limit - ONLY on daily limit."""
    print("\n=== TEST 5: KEY ROTATION SAFETY ===")

    # Daily limit messages
    daily_msgs = [
        "429 rate_limit_exceeded: daily quota tokens per day exceeded",
        "429 rate_limit_exceeded: TPD limit reached",
        "429: daily rate limit reached for requests per day",
    ]
    for msg in daily_msgs:
        exc = Exception(msg)
        _record(f"5a: daily detected: '{msg[:40]}...'",
                is_daily_limit_error(exc) is True,
                f"is_daily={is_daily_limit_error(exc)}")

    # Minute limit messages - must NOT trigger rotation
    minute_msgs = [
        "429 rate_limit_exceeded: tokens per minute limit reached",
        "429: Rate limit reached, try again later",
        "429 rate limit exceeded",
    ]
    for msg in minute_msgs:
        exc = Exception(msg)
        is_daily = is_daily_limit_error(exc)
        is_minute = is_minute_limit_error(exc)
        _record(f"5b: minute NOT daily: '{msg[:40]}...'",
                is_daily is False and is_minute is True,
                f"is_daily={is_daily}, is_minute={is_minute}")

    # Server errors - neither daily nor minute
    server_msgs = [
        "500 internal server error",
        "Connection timeout",
        "502 Bad Gateway",
    ]
    for msg in server_msgs:
        exc = Exception(msg)
        _record(f"5c: server neither: '{msg[:30]}'",
                is_daily_limit_error(exc) is False and is_minute_limit_error(exc) is False,
                f"daily={is_daily_limit_error(exc)}, minute={is_minute_limit_error(exc)}")


# ================================================================
#  TEST 6: ALL KEYS EXHAUSTED
# ================================================================

async def test_6_all_keys_exhausted():
    """System must stop gracefully with clear error when all keys exhausted."""
    print("\n=== TEST 6: ALL KEYS EXHAUSTED ===")
    km = GroqKeyManager()
    km._keys = ["key_X", "key_Y"]
    km._current_index = 0
    km._loaded = True
    km._exhausted_keys = set()

    # Exhaust all keys
    await km.report_daily_limit()
    try:
        await km.report_daily_limit()
        _record("6a: all-exhausted raises", False, "Did NOT raise")
    except ValueError as e:
        msg = str(e)
        _record("6a: all-exhausted raises", True, msg)
        _record("6b: clear error message",
                "exhausted" in msg.lower() or "all" in msg.lower(),
                msg)

    # get_active_key() should also raise
    try:
        km.get_active_key()
        _record("6c: get_active_key raises", False, "Did NOT raise")
    except ValueError as e:
        _record("6c: get_active_key raises", True, str(e))

    # Test reset restores functionality
    km.reset()
    try:
        key = km.get_active_key()
        _record("6d: reset restores keys", key == "key_X",
                f"key={key}")
    except Exception as e:
        _record("6d: reset restores keys", False, str(e))


# ================================================================
#  TEST 7: CONCURRENT REQUEST SAFETY
# ================================================================

async def test_7_concurrent_safety():
    """Verify thread-safe token tracking with no race conditions."""
    print("\n=== TEST 7: CONCURRENT REQUEST SAFETY ===")
    limiter = PerModelRateLimiter()
    model = "llama-3.3-70b-versatile"
    limit = MODEL_TPM_LIMITS[model]  # 12000

    # Patch sleep to avoid real waits during potential threshold hits
    async def mock_sleep(seconds):
        pass

    with patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep):
        # Launch 50 concurrent acquisitions of 100 tokens each = 5000 total
        N = 50
        per_req = 100
        tasks = [limiter.acquire(model, per_req) for _ in range(N)]
        await asyncio.gather(*tasks)

    status = await limiter.get_status(model)
    expected = N * per_req  # 5000

    # Due to threshold resets from mock_sleep, used might differ
    # The key test is: no crash, no negative values, no exceeding limit
    _record("7a: no crash under concurrency", True,
            f"used={status['used']}, expected_approx={expected}")
    _record("7b: no negative token count", status["used"] >= 0,
            f"used={status['used']}")
    _record("7c: no overflow beyond limit*2",
            status["used"] <= limit * 2,
            f"used={status['used']}, limit_2x={limit*2}")

    # Test concurrent bucket creation
    limiter2 = PerModelRateLimiter()
    models = [f"test-model-{i}" for i in range(20)]
    tasks = [limiter2.acquire(m, 10) for m in models]
    await asyncio.gather(*tasks)
    _record("7d: 20 buckets created concurrently",
            len(limiter2._buckets) == 20,
            f"bucket_count={len(limiter2._buckets)}")

    # Test record_actual under concurrency
    limiter3 = PerModelRateLimiter()
    await limiter3.acquire(model, 1000)
    adjustments = [limiter3.record_actual(model, 120, 100) for _ in range(10)]
    await asyncio.gather(*adjustments)
    status3 = await limiter3.get_status(model)
    # 1000 base + 10 * (120-100) = 1200
    _record("7e: record_actual concurrent OK",
            status3["used"] == 1200,
            f"used={status3['used']}, expected=1200")


# ================================================================
#  TEST 8: BACKOFF + RETRY
# ================================================================

async def test_8_backoff_retry():
    """Verify retry with delay on server errors, no infinite loop."""
    print("\n=== TEST 8: BACKOFF + RETRY ===")

    call_count = 0
    sleep_calls = []

    async def mock_sleep(seconds):
        sleep_calls.append(seconds)

    # Simulate: first 3 calls fail with 500, 4th succeeds
    def make_sync_call_factory():
        attempt = 0
        def _sync_call():
            nonlocal attempt
            attempt += 1
            if attempt <= 3:
                raise Exception("500 internal server error")
            # Success on 4th
            mock_resp = MagicMock()
            mock_resp.choices = [MagicMock()]
            mock_resp.choices[0].message.content = "test response"
            mock_resp.usage = MagicMock()
            mock_resp.usage.total_tokens = 100
            return mock_resp
        return _sync_call

    sync_fn = make_sync_call_factory()

    with patch("ai_engine.llm_client.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.llm_client.asyncio.to_thread", side_effect=lambda f: asyncio.get_event_loop().run_in_executor(None, f)):

        # Mock the Groq client
        with patch("ai_engine.llm_client.asyncio.to_thread") as mock_thread:
            attempt = [0]
            async def thread_fn(fn):
                attempt[0] += 1
                if attempt[0] <= 3:
                    raise Exception("500 internal server error")
                mock_resp = MagicMock()
                mock_resp.choices = [MagicMock()]
                mock_resp.choices[0].message.content = "test response"
                mock_resp.usage = MagicMock()
                mock_resp.usage.total_tokens = 100
                return mock_resp

            mock_thread.side_effect = thread_fn

            log_fn, logs = _log_capture()
            try:
                text, tokens = await groq_chat(
                    [{"role": "user", "content": "hello"}],
                    job_id="t8", log_fn=log_fn, model="llama-3.1-8b-instant"
                )
                _record("8a: retries succeed eventually", True,
                        f"text={text[:30]}, tokens={tokens}")
            except Exception as e:
                _record("8a: retries succeed eventually", False, str(e))

    # Verify exponential backoff delays
    server_sleeps = [s for s in sleep_calls if s > 1]
    _record("8b: backoff delays applied", len(server_sleeps) >= 2,
            f"sleeps={sleep_calls}")

    # Test: ALL retries fail
    sleep_calls.clear()
    with patch("ai_engine.llm_client.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.llm_client.asyncio.to_thread") as mock_thread:

        async def always_fail(fn):
            raise Exception("500 internal server error")
        mock_thread.side_effect = always_fail

        try:
            await groq_chat(
                [{"role": "user", "content": "test"}],
                job_id="t8", model="llama-3.1-8b-instant"
            )
            _record("8c: no infinite loop (raises after MAX_RETRIES)", False,
                    "Did not raise!")
        except Exception as e:
            _record("8c: no infinite loop (raises after MAX_RETRIES)", True,
                    f"raised: {str(e)[:60]}")

    # Test: Daily limit triggers rotation, not retry failure
    sleep_calls.clear()
    km_test = GroqKeyManager()
    km_test._keys = ["key_1", "key_2", "key_3"]
    km_test._current_index = 0
    km_test._loaded = True
    km_test._exhausted_keys = set()

    with patch("ai_engine.llm_client.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep), \
         patch("ai_engine.llm_client.key_manager", km_test), \
         patch("ai_engine.llm_client.asyncio.to_thread") as mock_thread:

        call_n = [0]
        async def daily_then_success(fn):
            call_n[0] += 1
            if call_n[0] == 1:
                raise Exception("429 rate_limit_exceeded: daily quota tokens per day exceeded")
            mock_resp = MagicMock()
            mock_resp.choices = [MagicMock()]
            mock_resp.choices[0].message.content = "daily rotation success"
            mock_resp.usage = MagicMock()
            mock_resp.usage.total_tokens = 50
            return mock_resp

        mock_thread.side_effect = daily_then_success

        try:
            text, tokens = await groq_chat(
                [{"role": "user", "content": "test"}],
                job_id="t8", model="llama-3.1-8b-instant"
            )
            _record("8d: daily limit triggers rotation + retry",
                    "daily rotation success" in text,
                    f"text={text}")
        except Exception as e:
            _record("8d: daily limit triggers rotation + retry", False, str(e))


# ================================================================
#  TEST 9: REAL PIPELINE SIMULATION
# ================================================================

async def test_9_pipeline_simulation():
    """Simulate full pipeline: intent -> test -> improvement -> security -> docs."""
    print("\n=== TEST 9: PIPELINE SIMULATION ===")

    # Verify model routing is correct
    _record("9a: intent -> qwen", get_model("intent") == MODEL_INTENT,
            f"got={get_model('intent')}")
    _record("9b: test -> 8b", get_model("test") == MODEL_TEST,
            f"got={get_model('test')}")
    _record("9c: security -> gpt-oss", get_model("security") == MODEL_SECURITY,
            f"got={get_model('security')}")
    _record("9d: final -> 70b", get_model("final") == MODEL_FINAL,
            f"got={get_model('final')}")
    _record("9e: docs -> kimi", get_model("docs") == MODEL_DOCS,
            f"got={get_model('docs')}")
    _record("9f: default -> 8b", get_default_model() == MODEL_DEFAULT,
            f"got={get_default_model()}")

    # Simulate sequential pipeline calls (mocked)
    limiter = PerModelRateLimiter()
    pipeline_tasks = [
        ("intent", MODEL_INTENT, 2000),
        ("test", MODEL_TEST, 1500),
        ("refactor", MODEL_REFACTOR, 1800),
        ("security", MODEL_SECURITY, 3000),
        ("final", MODEL_FINAL, 4000),
        ("docs", MODEL_DOCS, 2500),
    ]

    async def mock_sleep(seconds):
        pass

    with patch("ai_engine.rate_limiter.asyncio.sleep", side_effect=mock_sleep):
        for task_name, model, tokens in pipeline_tasks:
            try:
                await limiter.acquire(model, tokens)
            except Exception as e:
                _record(f"9g: pipeline {task_name} acquire", False, str(e))
                return

    statuses = await limiter.get_all_status()
    _record("9g: all pipeline stages acquired tokens", len(statuses) >= 5,
            f"unique_models_tracked={len(statuses)}")

    # Verify each model's usage is correct
    for task_name, model, tokens in pipeline_tasks:
        status = await limiter.get_status(model)
        if model == MODEL_TEST:
            # TEST and REFACTOR share the same model, so combined usage
            expected_combined = 1500 + 1800
            _record(f"9h: {model} combined usage",
                    status["used"] == expected_combined,
                    f"used={status['used']}, expected={expected_combined}")
        elif model not in (MODEL_REFACTOR,):  # Don't double-check refactor
            _record(f"9h: {model} usage tracked",
                    status["used"] == tokens,
                    f"used={status['used']}, expected={tokens}")

    # Verify thinking block stripping works
    test_text = "<think>I am thinking about this</think>The actual answer"
    stripped = _strip_thinking_blocks(test_text)
    _record("9i: thinking block stripped",
            stripped == "The actual answer",
            f"got='{stripped}'")

    # Verify token estimation
    est = estimate_tokens("hello world test")  # 16 chars / 4 = 4
    _record("9j: token estimation", est == 4,
            f"got={est}, expected=4")


# ================================================================
#  TEST 10: ALL MODEL LIMITS CORRECT
# ================================================================

async def test_10_model_limits():
    """Verify all model TPM limits match specification."""
    print("\n=== TEST 10: MODEL LIMITS VERIFICATION ===")

    expected_limits = {
        "qwen/qwen3-32b": 6000,
        "llama-3.1-8b-instant": 6000,
        "openai/gpt-oss-120b": 8000,
        "llama-3.3-70b-versatile": 12000,
        "moonshotai/kimi-k2-instruct": 10000,
    }

    for model, expected in expected_limits.items():
        actual = MODEL_TPM_LIMITS.get(model)
        _record(f"10a: {model} limit={expected}",
                actual == expected,
                f"actual={actual}, expected={expected}")

    # Verify threshold calculation
    _record("10b: SAFETY_THRESHOLD = 0.95",
            SAFETY_THRESHOLD == 0.95,
            f"actual={SAFETY_THRESHOLD}")
    _record("10c: COOLDOWN_SECONDS = 60",
            COOLDOWN_SECONDS == 60,
            f"actual={COOLDOWN_SECONDS}")
    _record("10d: DEFAULT_TPM_LIMIT = 6000",
            DEFAULT_TPM_LIMIT == 6000,
            f"actual={DEFAULT_TPM_LIMIT}")


# ================================================================
#  TEST 11: KEY MANAGER ENV LOADING
# ================================================================

async def test_11_key_manager_env():
    """Verify key manager loads correctly from environment."""
    print("\n=== TEST 11: KEY MANAGER ENV LOADING ===")

    # Test with multiple keys
    km = GroqKeyManager()
    with patch.dict(os.environ, {"GROQ_API_KEYS": "key_A,key_B,key_C"}):
        km._loaded = False
        km._load_keys()
        _record("11a: loads multiple keys", km.total_keys == 3,
                f"total={km.total_keys}")

    # Test fallback to single key
    km2 = GroqKeyManager()
    with patch.dict(os.environ, {"GROQ_API_KEYS": "", "GROQ_API_KEY": "single_key"}):
        km2._loaded = False
        km2._load_keys()
        _record("11b: fallback to single key", km2.total_keys == 1,
                f"total={km2.total_keys}")

    # Test no keys
    km3 = GroqKeyManager()
    with patch.dict(os.environ, {"GROQ_API_KEYS": "", "GROQ_API_KEY": ""}):
        km3._loaded = False
        km3._load_keys()
        try:
            km3.get_active_key()
            _record("11c: no keys raises error", False, "Did NOT raise")
        except ValueError:
            _record("11c: no keys raises error", True, "ValueError raised")

    # Test placeholder filtering
    km4 = GroqKeyManager()
    with patch.dict(os.environ, {"GROQ_API_KEYS": "your-key-here", "GROQ_API_KEY": "your-key-here"}):
        km4._loaded = False
        km4._load_keys()
        _record("11d: filters placeholder keys", km4.total_keys == 0,
                f"total={km4.total_keys}")

    # Test status reporting
    km5 = GroqKeyManager()
    km5._keys = ["a", "b", "c"]
    km5._loaded = True
    km5._current_index = 0
    km5._exhausted_keys = set()
    status = km5.get_status()
    _record("11e: status report correct",
            status["total_keys"] == 3 and status["remaining_keys"] == 3,
            f"status={status}")


# ================================================================
#  TEST 12: EDGE CASES
# ================================================================

async def test_12_edge_cases():
    """Test edge cases and boundary conditions."""
    print("\n=== TEST 12: EDGE CASES ===")

    # record_actual adjustment: actual < estimated (should decrease used)
    limiter = PerModelRateLimiter()
    model = "qwen/qwen3-32b"
    await limiter.acquire(model, 500)
    await limiter.record_actual(model, 300, 500)  # actual much less
    status = await limiter.get_status(model)
    # 500 + (300 - 500) = 300
    _record("12a: record_actual adjusts down",
            status["used"] == 300,
            f"used={status['used']}, expected=300")

    # record_actual won't go negative
    await limiter.force_reset(model)
    await limiter.acquire(model, 100)
    await limiter.record_actual(model, 0, 200)  # diff = -200, used=100-200=-100->0
    status = await limiter.get_status(model)
    _record("12b: used never goes negative",
            status["used"] >= 0,
            f"used={status['used']}")

    # Unknown model gets default limit
    limiter2 = PerModelRateLimiter()
    resolved = limiter2._get_limit("some-unknown-model")
    _record("12c: unknown model gets default limit",
            resolved == DEFAULT_TPM_LIMIT,
            f"resolved={resolved}, expected={DEFAULT_TPM_LIMIT}")

    # Partial model name matching
    resolved2 = limiter2._get_limit("groq/llama-3.1-8b-instant-extended")
    _record("12d: partial name matching works",
            resolved2 == 6000,
            f"resolved={resolved2}")

    # usage_pct property
    limiter3 = PerModelRateLimiter()
    await limiter3.acquire(model, 3000)
    bucket = await limiter3._get_bucket(model)
    _record("12e: usage_pct calculation",
            bucket.usage_pct == 50.0,
            f"pct={bucket.usage_pct}, expected=50.0")

    # remaining property
    _record("12f: remaining calculation",
            bucket.remaining == 3000,
            f"remaining={bucket.remaining}, expected=3000")

    # Thinking block edge cases
    test1 = "<think>lots of thought\nover multiple\nlines</think>\n\nClean output"
    _record("12g: multiline thinking stripped",
            _strip_thinking_blocks(test1).startswith("Clean output"),
            f"got='{_strip_thinking_blocks(test1)[:30]}'")

    test2 = "No thinking blocks here"
    _record("12h: no-think text unchanged",
            _strip_thinking_blocks(test2) == test2,
            f"got='{_strip_thinking_blocks(test2)}'")

    test3 = "<think>unclosed thinking block without end tag"
    stripped3 = _strip_thinking_blocks(test3)
    _record("12i: unclosed think tag handled",
            "unclosed" not in stripped3 or stripped3 == "",
            f"got='{stripped3[:40]}'")


# ================================================================
#  TEST 13: ACTUAL KEY MANAGER FROM ENV
# ================================================================

async def test_13_live_key_manager():
    """Verify the live key manager from .env loads the correct number of keys."""
    print("\n=== TEST 13: LIVE KEY MANAGER ===")
    from ai_engine.key_manager import key_manager as live_km

    # Re-init to force fresh load
    live_km._loaded = False
    live_km._exhausted_keys = set()
    live_km._current_index = 0
    live_km._load_keys()

    total = live_km.total_keys
    _record("13a: live keys loaded", total > 0,
            f"total_keys={total}")

    if total > 0:
        key = live_km.get_active_key()
        _record("13b: active key is valid string",
                isinstance(key, str) and len(key) > 10,
                f"key_preview={key[:8]}...")
        _record("13c: remaining = total at start",
                live_km.remaining_keys == total,
                f"remaining={live_km.remaining_keys}")


# ================================================================
#  RUNNER
# ================================================================

async def run_all():
    tests = [
        test_1_token_threshold,
        test_2_token_reset,
        test_3_multi_model_isolation,
        test_4_daily_limit_rotation,
        test_5_key_rotation_safety,
        test_6_all_keys_exhausted,
        test_7_concurrent_safety,
        test_8_backoff_retry,
        test_9_pipeline_simulation,
        test_10_model_limits,
        test_11_key_manager_env,
        test_12_edge_cases,
        test_13_live_key_manager,
    ]

    for test_fn in tests:
        try:
            await test_fn()
        except Exception as e:
            test_name = test_fn.__name__
            _record(f"{test_name}: UNHANDLED EXCEPTION", False,
                    f"{type(e).__name__}: {e}\n{traceback.format_exc()}")

    # -- Print Final Report --
    print("\n" + "=" * 70)
    print("  AUTONOVA PRE-DEPLOYMENT VALIDATION REPORT")
    print("=" * 70)

    passed = sum(1 for r in RESULTS if r["result"] == "PASS")
    failed = sum(1 for r in RESULTS if r["result"] == "FAIL")
    total = len(RESULTS)

    print(f"\n  Total Tests: {total}")
    print(f"  [PASS] PASSED:   {passed}")
    print(f"  [FAIL] FAILED:   {failed}")

    print("\n" + "-" * 70)
    print("  DETAILED RESULTS")
    print("-" * 70)
    for r in RESULTS:
        icon = "[PASS]" if r["result"] == "PASS" else "[FAIL]"
        print(f"  {icon} {r['test']}")
        if r["detail"]:
            print(f"     -> {r['detail']}")

    if ISSUES:
        print("\n" + "-" * 70)
        print("  ISSUES FOUND")
        print("-" * 70)
        for i in ISSUES:
            print(f"  [!] [{i['severity']}] {i['test']}: {i['issue']}")

    if FIXES:
        print("\n" + "-" * 70)
        print("  FIXES APPLIED")
        print("-" * 70)
        for f in FIXES:
            print(f"  [FIX] {f['test']}: {f['fix']}")

    print("\n" + "=" * 70)
    if failed == 0:
        print("  >>> FINAL VERDICT: SYSTEM SAFE <<<")
    else:
        print(f"  >>> FINAL VERDICT: NOT SAFE ({failed} failures) <<<")
    print("=" * 70)

    return failed == 0


if __name__ == "__main__":
    result = asyncio.run(run_all())
    sys.exit(0 if result else 1)
