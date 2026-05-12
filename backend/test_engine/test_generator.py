"""
Phase 6 - Test Generation (test_engine/test_generator.py)

Uses Qwen 3 32B (MODEL_TEST) to generate unit tests per function.
  1. Loads function registry from metadata_registry/functions.json
  2. Loads intent registry from intent_registry/intents.json
  3. Loads mismatch data from mismatch_registry/mismatches.json
  4. For each testable function, builds prompt using INTENT (not implementation)
  5. Test categories: normal cases, edge cases, failure cases, logic validation
  6. Batches functions by source file, 6 per LLM call
  7. Builds test file with proper imports
  8. Saves to generated_tests/ directory and test_mapping.json
  9. Has fallback whole-file mode if no function registry

On success: sets status to TEST_EXECUTED, chains to
test_engine.test_runner.run_test_execution.
"""

import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

from models.job import get_job, update_job, JobStatus
from services.workspace import (
    get_extracted_path,
    get_metadata_registry_path,
    get_intent_registry_path,
    get_mismatch_registry_path,
    get_generated_tests_path,
    get_reports_path,
    get_workspace_path,
    append_log,
)
from ai_engine.llm_client import MAX_OUTPUT_TOKENS, MAX_PROMPT_CHARS, MAX_FILE_CHARS, groq_chat
from ai_engine.model_router import MODEL_TEST

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BATCH_SIZE = 1               # Functions per LLM call
MAX_SNIPPET_CHARS = 400      # Source snippet chars included per function
LANG_EXTS = {
    "Python":     {".py"},
    "Java":       {".java"},
    "JavaScript": {".js", ".jsx", ".mjs"},
    "TypeScript": {".ts", ".tsx"},
    "C":          {".c", ".h"},
}
SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}


def _iter_files_safe(root: Path) -> Generator[Path, None, None]:
    """Safely iterate files under root, skipping SKIP_DIRS and inaccessible paths."""
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue


# ---------------------------------------------------------------------------
# Python test post-processing: fix missing stdlib imports
# ---------------------------------------------------------------------------

# Map of stdlib symbol → import statement to inject if the symbol is used
# but not already imported in the generated test file.
_PY_AUTO_IMPORTS: List[Tuple[str, str]] = [
    ("sys.",        "import sys"),
    ("os.",         "import os"),
    ("math.",       "import math"),
    ("random.",     "import random"),
    ("time.",       "import time"),
    ("datetime.",   "from datetime import datetime"),
    ("pathlib.",    "from pathlib import Path"),
    ("re.",         "import re"),
    ("json.",       "import json"),
    ("io.",         "import io"),
    ("copy.",       "import copy"),
    ("collections.","import collections"),
    ("itertools.",  "import itertools"),
    ("functools.",  "import functools"),
    ("typing.",     "from typing import Any, List, Dict, Optional"),
    ("unittest.",   "import unittest"),
    ("mock.",       "from unittest import mock"),
    ("MagicMock",   "from unittest.mock import MagicMock, patch"),
    ("pytest.raises","import pytest"),
    ("np.",         "import numpy as np"),
    ("pd.",         "import pandas as pd"),
]

def _fix_python_imports(code: str) -> str:
    """
    Scan generated Python test code for stdlib/common references that are
    used but not yet imported, and inject the missing import lines right
    after the last existing import statement (or at the top if none).
    """
    existing = set(re.findall(r"^(?:import|from)\s+\S+", code, re.MULTILINE))
    to_add: List[str] = []
    for symbol, import_stmt in _PY_AUTO_IMPORTS:
        already = any(
            symbol.split(".")[0] in line or import_stmt in line
            for line in existing
        )
        if already:
            continue
        if symbol in code:
            to_add.append(import_stmt)

    if not to_add:
        return code

    # Deduplicate while preserving order
    seen: set = set()
    unique: List[str] = []
    for s in to_add:
        if s not in seen:
            seen.add(s)
            unique.append(s)

    # Insert after the last import line at the top of the file
    lines = code.splitlines()
    last_import_idx = -1
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("import ") or stripped.startswith("from "):
            last_import_idx = i
    insert_at = last_import_idx + 1 if last_import_idx >= 0 else 0
    for stmt in reversed(unique):
        lines.insert(insert_at, stmt)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _load_json(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _should_test(fn: dict) -> bool:
    """Return True if this function should have tests generated."""
    name = fn.get("name", "")
    if name.startswith("test_"):
        return False
    if name.startswith("_") and not name.startswith("__"):
        return False
    if name.startswith("__") and name not in ("__init__", "__call__"):
        return False
    return True


def _file_to_module(file_path: str) -> str:
    """Convert a relative file path to a Python dotted module path."""
    p = file_path.replace("\\", "/")
    if p.endswith(".py"):
        p = p[:-3]
    return p.replace("/", ".")


def _is_valid_module(module: str) -> bool:
    """Return True if every part of a dotted module name is a valid Python identifier."""
    import keyword
    return all(
        part.isidentifier() and not keyword.iskeyword(part)
        for part in module.split(".")
    )


def _importlib_import_block(file_path: str, names: List[str]) -> str:
    """
    Generate importlib-based import code for files whose names are not valid
    Python identifiers (e.g. 'calculator (1).py' with spaces/parentheses).

    Produces:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location("alias", "relative/path.py")
        _mod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        factorial = _mod.factorial
    """
    # Build a safe alias: strip extension, replace non-alnum chars with _
    alias = re.sub(r"[^a-zA-Z0-9]", "_", file_path.replace("\\", "/").rsplit(".", 1)[0])
    alias = alias.strip("_") or "module"
    # Use forward slashes; Docker/Linux working dir is /app
    rel = file_path.replace("\\", "/")
    mod_var = f"_mod_{alias}"
    lines = [
        "import importlib.util as _ilu",
        f'_spec = _ilu.spec_from_file_location("{alias}", "{rel}")',
        f"{mod_var} = _ilu.module_from_spec(_spec)",
        f"_spec.loader.exec_module({mod_var})",
    ]
    for name in names:
        lines.append(f"{name} = {mod_var}.{name}")
    return "\n".join(lines)


def _is_test_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or path.parent.name.lower() in {"test", "tests", "__tests__", "spec", "specs"}
    )


def _detect_framework(root: Path, lang: str) -> str:
    """
    Detect web/test framework in use.
    Returns 'flask', 'django', 'fastapi', or 'plain'.
    """
    if lang != "Python":
        return "plain"
    indicators = {
        "flask":   ["from flask import", "import flask", "Flask(__name__)", "= Flask("],
        "django":  ["from django", "import django", "django.db"],
        "fastapi": ["from fastapi import", "import fastapi", "FastAPI()"],
    }
    for f in sorted(_iter_files_safe(root)):
        if f.suffix != ".py" or _is_test_file(f):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")[:3000]
        except Exception:
            continue
        for fw, patterns in indicators.items():
            if any(p in content for p in patterns):
                return fw
    return "plain"


def _find_flask_app_module(root: Path, by_file: Dict) -> str:
    """Return the dotted module name that contains the Flask app instance."""
    # Prefer common names in the file registry
    preferred = {"app", "main", "application", "wsgi", "run", "server"}
    for fp in by_file:
        if Path(fp).stem.lower() in preferred:
            mod = _file_to_module(fp)
            if _is_valid_module(mod):
                return mod
    # Scan all Python files for Flask app creation
    for f in sorted(_iter_files_safe(root)):
        if f.suffix != ".py" or _is_test_file(f):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")[:3000]
        except Exception:
            continue
        if "Flask(__name__)" in content or "= Flask(" in content:
            rel = str(f.relative_to(root)).replace("\\", "/")
            mod = _file_to_module(rel)
            if _is_valid_module(mod):
                return mod
    return "app"


def _flask_fixture_block(app_module: str) -> str:
    """
    Generate proper Flask testing fixtures.
    - Wraps db.create_all() inside app_context (required by Flask-SQLAlchemy).
    - Provides both app_instance and client fixtures.
    - Uses in-memory SQLite to avoid production DB side-effects.
    """
    return (
        "@pytest.fixture\n"
        "def app_instance():\n"
        f"    from {app_module} import app as _flask_app\n"
        "    _flask_app.config['TESTING'] = True\n"
        "    _flask_app.config['WTF_CSRF_ENABLED'] = False\n"
        "    _flask_app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'\n"
        "    with _flask_app.app_context():\n"
        "        try:\n"
        f"            from {app_module} import db\n"
        "            db.create_all()\n"
        "        except ImportError:\n"
        "            pass\n"
        "        yield _flask_app\n"
        "        try:\n"
        f"            from {app_module} import db as _db\n"
        "            _db.session.remove()\n"
        "            _db.drop_all()\n"
        "        except Exception:\n"
        "            pass\n"
        "\n\n"
        "@pytest.fixture\n"
        "def client(app_instance):\n"
        "    return app_instance.test_client()\n"
    )


# ---------------------------------------------------------------------------
# Function-level prompt builders
# ---------------------------------------------------------------------------

def _build_function_block(fn: dict, intent: Optional[dict], mismatch: Optional[dict]) -> str:
    """Build a structured description of one function for the prompt."""
    name = fn.get("name", "unknown")
    params = fn.get("parameters", [])
    return_type = fn.get("return_type", "")
    docstring = fn.get("docstring", "")
    class_name = fn.get("class_name", "")

    param_str = ", ".join(
        f"{p['name']}: {p['type_hint']}" if p.get("type_hint") else p["name"]
        for p in params
    )
    qualified = f"{class_name}.{name}" if class_name else name
    sig = f"{qualified}({param_str})"
    if return_type:
        sig += f" -> {return_type}"

    parts = [f"### `{sig}`"]

    if docstring:
        parts.append(f"Docstring: {docstring[:200]}")

    if intent:
        if intent.get("purpose"):
            parts.append(f"Purpose: {intent['purpose']}")
        if intent.get("inputs"):
            parts.append(f"Expected inputs: {intent['inputs']}")
        if intent.get("outputs"):
            parts.append(f"Expected outputs: {intent['outputs']}")
        if intent.get("edge_cases"):
            parts.append(f"Edge cases: {intent['edge_cases']}")
        if intent.get("test_focus"):
            parts.append(f"Test focus: {intent['test_focus']}")
        if intent.get("failure_conditions"):
            parts.append(f"Failure conditions: {intent['failure_conditions']}")
    else:
        parts.append(f"Parameters: {param_str or 'none'}")
        if return_type:
            parts.append(f"Returns: {return_type}")

    if mismatch and mismatch.get("has_mismatch"):
        parts.append(
            f"WARNING - INTENT MISMATCH ({mismatch.get('mismatch_type', 'unknown')}): "
            f"{mismatch.get('explanation', '')}"
        )
        parts.append(
            "IMPORTANT: Test the INTENDED behavior described above, "
            "not the current (possibly buggy) implementation."
        )

    snippet = fn.get("source_snippet", "")
    if snippet:
        trimmed = snippet[:MAX_SNIPPET_CHARS]
        if len(snippet) > MAX_SNIPPET_CHARS:
            trimmed += "\n    # ..."
        parts.append(f"Implementation (for reference only):\n```\n{trimmed}\n```")

    return "\n".join(parts)


def _system_prompt(lang: str, framework: str = "plain") -> str:
    if lang == "Python":
        base = (
            "You are an expert Python test engineer. "
            "Generate pytest test functions from function intent descriptions.\n\n"
            "RULES:\n"
            "- Base tests on the INTENT description, NOT the implementation code\n"
            "- If a MISMATCH warning is present, test the INTENDED behavior (not what the buggy code does)\n"
            "- Name tests: test_{function_name}_{scenario} (e.g. test_add_positive, test_add_zero)\n"
            "- Each function needs at least: 1 normal case, 1 edge case, 1 error/exception case\n"
            "- Use @pytest.mark.parametrize for multiple input variations\n"
            "- CRITICAL: NEVER use the function name as a parameter name in @pytest.mark.parametrize\n"
            "  WRONG:   def test_add(add, a, b):  -- 'add' shadows the imported function\n"
            "  CORRECT: def test_add(a, b, expected):  -- only data params, call add(a, b) directly\n"
            "- Do NOT include import statements -- they are added separately\n"
            "- Return ONLY test function definitions -- no class wrappers, no imports, no explanations, no markdown\n"
        )
        if framework == "flask":
            base += (
                "\nFLASK-SPECIFIC RULES (CRITICAL -- follow exactly):\n"
                "- Fixtures `app_instance` and `client` are ALREADY PROVIDED -- accept them as parameters\n"
                "- For route/view functions: use `client` fixture to make HTTP requests\n"
                "  CORRECT:   def test_home(client): r = client.get('/'); assert r.status_code in (200, 302)\n"
                "  WRONG:     calling the route function directly or using form.validate_on_submit()\n"
                "- NEVER call form.validate_on_submit() in tests -- it always returns False outside a real HTTP request\n"
                "  Instead use: client.post('/path', data={'field': 'value'}, follow_redirects=True)\n"
                "- For protected routes (login required): first login then access the route:\n"
                "  client.post('/login', data={'email': 'test@x.com', 'password': 'pass'}, follow_redirects=True)\n"
                "  then client.get('/admin/dashboard')\n"
                "- When creating User/model instances with passwords, use werkzeug.security.generate_password_hash:\n"
                "  from werkzeug.security import generate_password_hash\n"
                "  user = User(email='t@t.com', password=generate_password_hash('pass'), role='ADMIN')\n"
                "- For DB operations inside tests, use: with app_instance.app_context(): ...\n"
                "- Use `follow_redirects=True` on POST requests to check the final page\n"
            )
        elif framework == "django":
            base += (
                "\nDJANGO-SPECIFIC RULES:\n"
                "- Use `client` fixture for HTTP testing\n"
                "- Add @pytest.mark.django_db for tests accessing the database\n"
            )
        return base
    if lang == "Java":
        return (
            "You are an expert Java test engineer using JUnit 5. "
            "Generate @Test methods from function intent descriptions.\n\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- If a MISMATCH warning is present, test the INTENDED behavior (not the buggy code)\n"
            "- Method names: should{Behavior}When{Condition}()\n"
            "- Use @Test, assertEquals, assertThrows — keep each test simple and direct\n"
            "- CRITICAL: Always instantiate with 'new ClassName()' — NEVER call methods as static\n"
            "  CORRECT:  Calculator calc = new Calculator(); assertEquals(5, calc.add(2, 3));\n"
            "  WRONG:    assertEquals(5, Calculator.add(2, 3));\n"
            "- SYNTAX RULES (Java compiler is strict — follow exactly):\n"
            "  * Every statement must end with a semicolon\n"
            "  * Every { must have a matching }\n"
            "  * Do NOT use lambda expressions or method references\n"
            "  * Do NOT use var keyword\n"
            "  * Use only: int, long, double, boolean, String as variable types\n"
            "  * For exceptions: assertThrows(ExceptionType.class, () -> { calc.method(args); });\n"
            "  * NEVER write incomplete expressions like: assertEquals(expected,\n"
            "- Do NOT include imports or class declaration -- only @Test method bodies\n"
            "- Return ONLY complete @Test method definitions, no explanations, no markdown\n"
        )
    if lang in ("JavaScript", "TypeScript"):
        return (
            f"You are an expert {lang} test engineer using Jest. "
            "Generate test cases from function intent descriptions.\n\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- If a MISMATCH warning is present, test the INTENDED behavior (not the buggy code)\n"
            "- Use describe() per function, test() or it() per case\n"
            "- Mock external dependencies with jest.mock() where needed\n"
            "- Do NOT include require/import statements -- added separately\n"
            "- SYNTAX RULES (CRITICAL -- Babel will fail if violated):\n"
            "  * NEVER use JS reserved words as variable names: const, let, var, class, function, return, if, else, for, while, do, switch, case, break, continue, new, delete, typeof, void, in, instanceof, this, super, import, export, default, extends, yield, await, async, static, of, get, set\n"
            "  * Use 'result', 'output', 'actual', 'value', 'res', 'ret' as variable names\n"
            "  * NEVER write: const { result } = ...\n"
            "  * CORRECT: const result = someFunction(1, 2);\n"
            "  * NEVER write: const result = function(...) {...}  inside test cases\n"
            "  * NEVER use arrow functions assigned to reserved-word variable names\n"
            "  * Each test() call must have a string description and a function body\n"
            "  * CORRECT: test('adds two numbers', () => { const result = add(1, 2); expect(result).toBe(3); });\n"
            "- Return ONLY the describe() blocks, no explanations, no markdown\n"
        )
    if lang == "C":
        return (
            "You are an expert C test engineer. "
            "Generate test functions using the CHECK macro from intent descriptions.\n\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- If a MISMATCH warning is present, test the INTENDED behavior (not the buggy code)\n"
            "- Function names: void test_{name}_{scenario}(void)\n"
            "- CRITICAL: Every function name must be UNIQUE -- NEVER define two functions with the same name\n"
            "  Use distinct suffixes: test_add_basic, test_add_negative, test_add_zero, test_add_overflow\n"
            "  WRONG: two functions both named test_multiply_invalid_input\n"
            "- Use CHECK(expr) for ALL assertions -- NEVER use assert() which aborts the process\n"
            "- CHECK(expr) is non-aborting: records failures and continues running\n"
            "- Example: void test_add_basic(void) { CHECK(add(2, 3) == 5); CHECK(add(0, 0) == 0); }\n"
            "- Do NOT include #include directives or main() -- already provided by the harness\n"
            "- Do NOT use markdown comments like '# comment' -- use C-style // or /* */ comments only\n"
            "- Use INT_MIN, INT_MAX, NULL freely -- <limits.h> is already included\n"
            "- Return ONLY void test_...() function definitions, no explanations\n"
        )
    return f"Generate comprehensive tests for these {lang} functions based on their intent descriptions."


def _user_prompt(file_path: str, fn_blocks: List[str]) -> str:
    blocks = "\n\n---\n\n".join(fn_blocks)
    return (
        f"Generate test cases for the following functions from `{file_path}`:\n\n"
        f"{blocks}\n\n"
        "---\n"
        "CRITICAL INSTRUCTIONS (FAILURE IS NOT AN OPTION):\n"
        "1. Generate test functions for ALL functions listed above.\n"
        "2. EXHAUSTIVE COVERAGE REQUIRED: You MUST write highly exhaustive test suites. Write at least 3 to 5 separate test functions for EACH individual target function. You must explicitly test normal cases, edge cases, invalid/empty inputs, and expected exceptions. Your goal is absolute 100% line coverage of the target source code.\n"
        "3. SYNTAX MUST BE FLAWLESS. Any syntax error, missing brace, typo, or type mismatch will crash the entire pipeline.\n"
        "4. STRICT NO-HALLUCINATION POLICY: Use exactly the parameters and return types specified. Do NOT pass arguments that don't exist. Do NOT call methods that aren't defined.\n"
        "5. Keep assertions simple, direct, and universally supported by the language's native/standard test runner.\n"
        "6. Return ONLY the raw valid test function definitions.\n"
        "7. ABSOLUTELY NO markdown formatting, NO imports, NO class wrappers, NO text summaries, and NO explanations.\n"
        "8. SKIP REASONING: Do NOT write long <think> reasoning blocks. Immediately output the code to avoid reaching token limits.\n"
        "9. FOR PYTHON / PYTEST ONLY: DO NOT pass undeclared variables into test function signatures (no fixtures). Write simple, flat test functions using local variables. DO NOT use decorators like @pytest.mark.parametrize."
    )


# ---------------------------------------------------------------------------
# Per-batch Groq call
# ---------------------------------------------------------------------------

def _sanitize_test_code(code: str, lang: str) -> str:
    """
    Final sanitization pass on generated test code before writing to disk.
    Removes any stray markdown fence lines (``` or ```java etc.) that the
    LLM may have left inside the code body — these cause compile errors in
    Java/C and SyntaxError in Python.
    """
    # Remove full fence blocks that somehow survived extraction
    code = re.sub(r"```[\w]*\n?", "", code)
    code = re.sub(r"\n?```", "", code)
    # Remove <think> tags that may appear mid-response
    code = re.sub(r"<think>.*?</think>", "", code, flags=re.DOTALL)
    return code.strip()


def _dedup_c_test_functions(code: str) -> str:
    """
    Remove duplicate void test_*() function definitions from C test code.
    The LLM sometimes generates the same function name twice; the second
    definition causes a 'redefinition' compiler error.
    Keeps the first occurrence of each function name.
    """
    seen: set = set()
    result: List[str] = []
    lines = code.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'^void\s+(test_\w+)\s*\(', line.strip())
        if m:
            fn_name = m.group(1)
            if fn_name in seen:
                # Skip the entire body of this duplicate function
                depth = 0
                started = False
                while i < len(lines):
                    depth += lines[i].count('{') - lines[i].count('}')
                    if '{' in lines[i]:
                        started = True
                    i += 1
                    if started and depth <= 0:
                        break
                continue
            seen.add(fn_name)
        result.append(line)
        i += 1
    return '\n'.join(result)


def _dedup_java_test_methods(code: str) -> str:
    """
    Remove duplicate Java @Test method definitions.
    The LLM sometimes generates two methods with the same name, causing
    'method X() is already defined in class' compile errors.
    Keeps the first occurrence of each method name.
    """
    seen: set = set()
    result: List[str] = []
    lines = code.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # Match: public void methodName() or void methodName()
        m = re.match(r'\s*(?:public\s+|private\s+)?void\s+(\w+)\s*\(', line)
        if m:
            method_name = m.group(1)
            if method_name in seen and method_name != 'main':
                # Skip the entire body of this duplicate method
                depth = 0
                started = False
                while i < len(lines):
                    depth += lines[i].count('{') - lines[i].count('}')
                    if '{' in lines[i]:
                        started = True
                    i += 1
                    if started and depth <= 0:
                        break
                continue
            seen.add(method_name)
        result.append(line)
        i += 1
    return '\n'.join(result)


def _fix_java_test(code: str) -> str:
    """
    Post-process generated Java @Test method bodies to fix common LLM errors:
    - Remove duplicate method definitions
    - Strip any markdown prose lines that slipped through
    - Ensure the code doesn't have unmatched braces that break the class wrapper
    """
    # First deduplicate methods
    code = _dedup_java_test_methods(code)

    lines = code.splitlines()
    fixed: List[str] = []
    for line in lines:
        stripped = line.strip()
        # Drop markdown-style comments (# ...) that are not valid Java
        if re.match(r'^#\s', stripped) and not stripped.startswith('#include'):
            fixed.append('//' + stripped[1:])
            continue
        # Drop lines that are pure English prose (no Java tokens)
        if stripped and not re.search(r'[;{}()=@\[\]"]|//|/\*|\*/', stripped):
            # Allow blank lines, single keywords, annotations
            if re.match(r'^[A-Za-z][a-z ]+[a-z]$', stripped) and len(stripped) > 15:
                continue
        fixed.append(line)

    # Balance braces: count open/close and add missing closes
    combined = '\n'.join(fixed)
    opens = combined.count('{')
    closes = combined.count('}')
    if opens > closes:
        combined += '\n' + ('}\n' * (opens - closes))
    return combined


def _extract_code(response: str, lang: str) -> str:
    """
    Extract only the code portion from an LLM response.

    Qwen 3 is a reasoning model. When thinking_budget is not suppressed it
    emits chain-of-thought either as raw prose or inside <think>...</think>
    tags before the actual code block. Writing that prose into a .py file
    causes SyntaxError at pytest collection time.

    Strategy (applied in order):
      0. Strip <think>...</think> blocks (Qwen 3 reasoning tags).
      1. Extract the last fenced code block if present (```python ... ```).
      2. Find the first line that looks like real code and return from there.
      3. Last resort: return the stripped response as-is.
    """
    # 0. Remove <think>...</think> reasoning blocks
    response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL).strip()

    # 1. Extract from fenced code block (handles ```python, ```py, ``` etc.)
    fence_matches = list(re.finditer(r"```[\w]*\n(.*?)```", response, re.DOTALL))
    if fence_matches:
        return fence_matches[-1].group(1).strip()

    # 2. Find first real-code line and return from there
    code_starters = {
        "Python":     re.compile(r"^(def |class |import |from |@|\s*#)"),
        "Java":       re.compile(r"^(@Test|@Display|public |private |void |import )"),
        "JavaScript": re.compile(r"^(describe\(|it\(|test\(|const |let |var |require)"),
        "TypeScript": re.compile(r"^(describe\(|it\(|test\(|const |let |var |import )"),
        "C":          re.compile(r"^(void test_|#include|int )"),
    }
    pattern = code_starters.get(lang, re.compile(r"^(def |class |import )"))
    lines = response.splitlines()
    for i, line in enumerate(lines):
        if pattern.match(line):
            return "\n".join(lines[i:]).strip()

    # 3. Last resort: return stripped response as-is
    return response.strip()


async def _llm_chat(messages, job_id, log_fn, max_tokens, temperature, model):
    """Call Groq (Qwen3-32b) for test generation."""
    return await groq_chat(
        messages=messages, job_id=job_id, log_fn=log_fn,
        max_tokens=max_tokens, temperature=temperature, model=model,
    )


async def _generate_batch(
    job_id: str,
    file_path: str,
    batch: List[dict],
    intents: dict,
    mismatches: dict,
    lang: str,
    framework: str = "plain",
) -> str:
    """Generate test function bodies for a batch of functions from one source file."""
    fn_blocks = [
        _build_function_block(
            fn,
            intents.get(fn.get("function_id", "")),
            mismatches.get(fn.get("function_id", "")),
        )
        for fn in batch
    ]
    try:
        response, tokens = await _llm_chat(
            messages=[
                {"role": "system", "content": _system_prompt(lang, framework)},
                {"role": "user",   "content": _user_prompt(file_path, fn_blocks)},
            ],
            job_id=job_id,
            log_fn=_log,
            max_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.2,
            model=MODEL_TEST,
        )
        _log(job_id, f"[TESTGEN] {file_path} batch ({len(batch)} fns): {tokens} tokens")

        code = _extract_code(response, lang)
        return code

    except Exception as exc:
        _log(job_id, f"[TESTGEN] Batch error for {file_path}: {exc}")
        return ""


# ---------------------------------------------------------------------------
# Import section builder
# ---------------------------------------------------------------------------

def _build_imports(
    lang: str,
    by_file: Dict[str, List[dict]],
    framework: str = "plain",
    app_module: str = "app",
    root: Path = None,
) -> str:
    """Build the import/require section for the assembled test file."""
    if lang == "Python":
        lines = ["import pytest", ""]
        # Add Flask fixtures before source imports so they're available to all tests
        if framework == "flask":
            lines.append(_flask_fixture_block(app_module))
            lines.append("")
        for fp, fns in sorted(by_file.items()):
            module = _file_to_module(fp)
            names: List[str] = []
            for fn in fns:
                n = fn.get("class_name") or fn.get("name", "")
                if n and n not in names:
                    names.append(n)
            if not names:
                continue
            if _is_valid_module(module):
                # Normal case: valid Python module name
                lines.append(f"from {module} import {', '.join(names)}")
            else:
                # Filename has spaces/parentheses/hyphens — use importlib
                lines.append(_importlib_import_block(fp, names))
        return "\n".join(lines)

    if lang == "Java":
        lines = [
            "import org.junit.jupiter.api.Test;",
            "import org.junit.jupiter.api.DisplayName;",
            "import static org.junit.jupiter.api.Assertions.*;",
        ]
        # Add imports for user classes (class name = file name without extension)
        for fp in sorted(by_file.keys()):
            cls_name = Path(fp).stem
            # Try to detect package from the source file using absolute path
            try:
                src = (root / fp) if root else Path(fp)
                if src.exists():
                    content = src.read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r"^\s*package\s+([\w.]+)\s*;", content, re.MULTILINE)
                    if m:
                        lines.append(f"import {m.group(1)}.{cls_name};")
            except Exception:
                pass
        return "\n".join(lines) + "\n"

    if lang in ("JavaScript", "TypeScript"):
        # Detect module system — scan both .js and .ts/.tsx source files
        module_type = "commonjs"
        if lang == "TypeScript":
            module_type = "esm"  # TypeScript projects default to ESM imports
        elif root:
            js_exts = {".js", ".ts", ".tsx", ".mjs"}
            for jf in _iter_files_safe(root):
                if jf.suffix not in js_exts:
                    continue
                if "test" in jf.name.lower() or _is_test_file(jf):
                    continue
                try:
                    content = jf.read_text(encoding="utf-8", errors="ignore")[:1000]
                    if re.search(r"\bimport\b.*\bfrom\b|\bexport\s+(default|const|function|class)\b", content):
                        module_type = "esm"
                        break
                except Exception:
                    pass

        lines = []
        for fp, fns in sorted(by_file.items()):
            mod = "./" + fp.replace("\\", "/").rsplit(".", 1)[0]
            # Standalone functions (no class)
            fn_names = list(dict.fromkeys(
                fn["name"] for fn in fns
                if fn.get("name") and not fn.get("class_name")
            ))
            # Class names that have methods in this file
            cls_names = list(dict.fromkeys(
                fn["class_name"] for fn in fns
                if fn.get("class_name")
            ))
            all_names = fn_names + cls_names
            if not all_names:
                continue
            if module_type == "esm":
                lines.append(f"import {{ {', '.join(all_names)} }} from '{mod}';")
            else:
                lines.append(f"const {{ {', '.join(all_names)} }} = require('{mod}');")
        return "\n".join(lines)

    if lang == "C":
        lines: List[str] = []
        # Include source files directly to get accurate type info and avoid
        # forward-declaration mismatches that silently break compilation.
        # #define main _src_main renames any main() in source files so our
        # test main() in the assembled file does not conflict.
        lines.append("/* Include source files so all types/definitions are available */")
        lines.append("#define main _src_main")
        for fp in sorted(by_file.keys()):
            include_path = fp.replace("\\", "/")
            lines.append(f'#include "{include_path}"')
        lines.append("#undef main")
        lines.append("")
        lines.append("#include <stdio.h>")
        lines.append("#include <stdlib.h>")
        lines.append("#include <string.h>")
        lines.append("#include <limits.h>")
        lines.append("")
        # Non-aborting CHECK macro — unlike assert() which calls abort() on failure,
        # CHECK records the failure and lets all remaining tests run.
        lines.append("/* Non-aborting test checker */")
        lines.append("static int _chk_fail = 0;")
        lines.append("#define CHECK(expr) \\")
        lines.append('    do { if (!(expr)) { printf("  FAIL: %s (line %d)\\n", #expr, __LINE__); _chk_fail++; } } while(0)')
        return "\n".join(lines) + "\n"

    return ""


# ---------------------------------------------------------------------------
# Final test file assembler
# ---------------------------------------------------------------------------

def _assemble(lang: str, imports: str, bodies: List[str]) -> str:
    body = "\n\n".join(b for b in bodies if b.strip())
    header = "# AUTO-GENERATED by AUTONOVA (function-level intent-driven tests)\n"
    if lang != "Python":
        header = "// AUTO-GENERATED by AUTONOVA (function-level intent-driven tests)\n"

    if lang == "Python":
        return f"{header}{imports}\n\n{body}\n"

    if lang == "Java":
        return (
            f"{header}{imports}\n\n"
            f"public class GeneratedTest {{\n\n"
            f"{body}\n\n"
            f"}}\n"
        )

    if lang in ("JavaScript", "TypeScript"):
        return f"{header}{imports}\n\n{body}\n"

    if lang == "C":
        fn_names = re.findall(r"void (test_\w+)\s*\(", body)
        # Non-aborting runner: resets _chk_fail before each test so failures
        # in one test do not affect the PASSED/FAILED count of later tests.
        call_lines = []
        for n in fn_names:
            call_lines.append(f'    _chk_fail = 0;')
            call_lines.append(f'    printf("Running {n}...\\n");')
            call_lines.append(f'    {n}();')
            call_lines.append(f'    if (_chk_fail == 0) printf("PASSED: {n}\\n");')
            call_lines.append(f'    else printf("FAILED: {n} (%d checks)\\n", _chk_fail);')
        calls = "\n".join(call_lines)
        return (
            f"{header}{imports}\n\n{body}\n\n"
            f"int main(void) {{\n{calls}\n"
            f"    return 0;\n}}\n"
        )

    return body


def _default_test_path(lang: str) -> str:
    return {
        "Python":     "tests/test_generated.py",
        "Java":       "src/test/java/GeneratedTest.java",
        "JavaScript": "generated.test.js",
        "TypeScript": "generated.test.ts",
        "C":          "test_generated.c",
    }.get(lang, "tests/test_generated.py")


# ---------------------------------------------------------------------------
# Fallback: whole-file approach (used when no function registry exists)
# ---------------------------------------------------------------------------

def _collect_source_files(root: Path, lang: str) -> List[Tuple[str, str]]:
    exts = LANG_EXTS.get(lang, {".py"})
    files: List[Tuple[str, str]] = []
    total = 0
    for f in sorted(_iter_files_safe(root)):
        if f.suffix not in exts or _is_test_file(f):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not content.strip():
            continue
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + "\n# ... (truncated)"
        rel = str(f.relative_to(root)).replace("\\", "/")
        files.append((rel, content))
        total += len(content)
        if total >= MAX_PROMPT_CHARS:
            break
    return files


def _collect_existing_tests(root: Path, lang: str, max_files: int = 3) -> List[Tuple[str, str]]:
    exts = LANG_EXTS.get(lang, {".py"})
    results: List[Tuple[str, str]] = []
    for f in sorted(_iter_files_safe(root)):
        if f.suffix not in exts or not _is_test_file(f):
            continue
        try:
            rel = str(f.relative_to(root)).replace("\\", "/")
            results.append((rel, f.read_text(encoding="utf-8", errors="ignore")[:4_000]))
        except Exception:
            continue
        if len(results) >= max_files:
            break
    return results


def _fallback_system_prompt(lang: str, framework: str, web_framework: str = "plain") -> str:
    if lang == "Python":
        base = (
            "You are an expert Python test engineer. Write comprehensive pytest test cases.\n\n"
            "RULES:\n"
            "- Use pytest (import pytest where needed)\n"
            "- Write test functions named test_*\n"
            "- Cover: normal cases, edge cases (None, empty, 0, negative), error/exception cases\n"
            "- Use @pytest.mark.parametrize for data-driven tests where appropriate\n"
            "- CRITICAL: Import ONLY from the exact module names shown in the source files\n"
            "  (e.g. if the source is 'app.py', use 'from app import ...', NOT 'from yourapplication import ...')\n"
            "- Return ONLY one Python file inside a ```python code block\n"
            "- First line must be: # GENERATED_FILE: tests/test_generated.py"
        )
        if web_framework == "flask":
            base += (
                "\n\nFLASK-SPECIFIC RULES (CRITICAL):\n"
                "- Include a proper @pytest.fixture for the Flask test client:\n"
                "  @pytest.fixture\n"
                "  def app_instance():\n"
                "      from app import app as _flask_app\n"
                "      _flask_app.config['TESTING'] = True\n"
                "      _flask_app.config['WTF_CSRF_ENABLED'] = False\n"
                "      _flask_app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'\n"
                "      with _flask_app.app_context():\n"
                "          try:\n"
                "              from app import db; db.create_all()\n"
                "          except ImportError: pass\n"
                "          yield _flask_app\n"
                "          try:\n"
                "              from app import db as _db; _db.session.remove(); _db.drop_all()\n"
                "          except Exception: pass\n"
                "  @pytest.fixture\n"
                "  def client(app_instance):\n"
                "      return app_instance.test_client()\n"
                "- Use `client` fixture for ALL HTTP route testing\n"
                "- NEVER call form.validate_on_submit() directly -- use client.post() instead\n"
                "- When creating models with passwords use werkzeug.security.generate_password_hash\n"
                "- For protected routes: login first via client.post('/login', data={...})\n"
                "- Use follow_redirects=True on POST requests\n"
            )
        return base
    if lang == "Java":
        return (
            f"You are an expert Java test engineer using {framework}.\n\n"
            "RULES:\n"
            "- Use JUnit 5 (@Test, @DisplayName, Assertions.assertEquals, assertThrows)\n"
            "- Include all required imports\n"
            "- Return ONLY one Java file inside a ```java code block\n"
            "- First line must be: // GENERATED_FILE: src/test/java/GeneratedTest.java"
        )
    if lang in ("JavaScript", "TypeScript"):
        ext = "typescript" if lang == "TypeScript" else "javascript"
        out = "generated.test.ts" if lang == "TypeScript" else "generated.test.js"
        return (
            f"You are an expert {lang} test engineer using Jest.\n\n"
            "RULES:\n"
            "- Use Jest (describe, it/test, expect matchers)\n"
            "- Mock external deps with jest.mock() where needed\n"
            "- SYNTAX RULES (CRITICAL -- Babel will crash if violated):\n"
            "  * NEVER use JS reserved words as variable names\n"
            "  * Reserved words include: const, let, var, class, function, return, if, else, for, while, new, delete, typeof, void, in, instanceof, this, super, import, export, default\n"
            "  * Use 'result', 'output', 'actual', 'value', 'res' as variable names\n"
            "  * CORRECT: const result = add(1, 2); expect(result).toBe(3);\n"
            "  * WRONG: const { result } = ...\n"
            f"- Return ONLY one {lang} file inside a ```{ext} code block\n"
            f"- First line must be: // GENERATED_FILE: {out}"
        )
    if lang == "C":
        return (
            "You are an expert C test engineer.\n\n"
            "RULES:\n"
            "- Use CHECK(expr) for ALL assertions -- NEVER use assert() which aborts the whole process\n"
            "- CHECK(expr) is a non-aborting macro already defined before your test functions\n"
            "- Define CHECK and _chk_fail at the top of your file:\n"
            "    static int _chk_fail = 0;\n"
            "    #define CHECK(expr) do { if (!(expr)) { printf(\"  FAIL: %s\\n\", #expr); _chk_fail++; } } while(0)\n"
            "- Write a main() that resets _chk_fail before each test and prints PASSED/FAILED:\n"
            "    _chk_fail = 0; printf(\"Running test_X...\\n\"); test_X();\n"
            "    if (_chk_fail == 0) printf(\"PASSED: test_X\\n\"); else printf(\"FAILED: test_X\\n\");\n"
            "- Include all necessary #include headers\n"
            "- Return ONLY one C file inside a ```c code block\n"
            "- First line must be: // GENERATED_FILE: test_generated.c"
        )
    return f"Generate comprehensive test cases for this {lang} code. Return one test file in a code block."


def _fallback_user_prompt(source_files: List[Tuple[str, str]], test_files: List[Tuple[str, str]]) -> str:
    parts = ["## Source files to test\n"]
    for rel, content in source_files:
        parts.append(f"### {rel}\n```\n{content}\n```\n")
    if test_files:
        parts.append("\n## Existing tests (style reference -- do NOT duplicate)\n")
        for rel, content in test_files:
            parts.append(f"### {rel}\n```\n{content}\n```\n")
    parts.append(
        "\nGenerate a complete, runnable test file covering all public functions "
        "and important edge cases not already covered.\n"
        "Return ONLY the test file code inside a single code block."
    )
    return "\n".join(parts)


def _parse_fallback_response(text: str, lang: str) -> Optional[Tuple[str, str]]:
    for pat in [r"```[\w+#-]*\n(.*?)```", r"```\n(.*?)```"]:
        m = re.search(pat, text, re.DOTALL)
        if m:
            code = m.group(1).strip()
            filename = _default_test_path(lang)
            for line in code.splitlines()[:5]:
                fm = re.search(r"(?:#|//)\s*GENERATED_FILE:\s*(\S+)", line)
                if fm:
                    filename = fm.group(1).strip()
                    break
            return filename, code
    return None


async def _run_fallback(
    job_id: str, lang: str, framework: str, root: Path, web_framework: str = "plain"
) -> Optional[Tuple[str, str]]:
    """Whole-file approach -- used when no function registry is available."""
    source_files = _collect_source_files(root, lang)
    test_files = _collect_existing_tests(root, lang)
    if not source_files:
        return None
    _log(job_id, f"[TESTGEN] Fallback: {len(source_files)} source files -> LLM ({MODEL_TEST})...")
    try:
        response, tokens = await _llm_chat(
            messages=[
                {"role": "system", "content": _fallback_system_prompt(lang, framework, web_framework)},
                {"role": "user",   "content": _fallback_user_prompt(source_files, test_files)},
            ],
            job_id=job_id,
            log_fn=_log,
            max_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.2,
            model=MODEL_TEST,
        )
        _log(job_id, f"[TESTGEN] Fallback response: {tokens} tokens")
        return _parse_fallback_response(response, lang)
    except Exception as exc:
        _log(job_id, f"[TESTGEN] Fallback error: {exc}")
        return None


# ---------------------------------------------------------------------------
# Test mapping writer
# ---------------------------------------------------------------------------

def _save_test_mapping(job_id: str, by_file: Dict[str, List[dict]], test_path: str) -> None:
    """Save test_mapping.json to generated_tests/ directory."""
    gen_dir = get_generated_tests_path(job_id)
    gen_dir.mkdir(parents=True, exist_ok=True)

    mapping = {}
    for file_path, fns in by_file.items():
        for fn in fns:
            fn_id = fn.get("function_id", fn.get("name", ""))
            mapping[fn_id] = {
                "source_file": file_path,
                "function_name": fn.get("name", ""),
                "class_name": fn.get("class_name", ""),
                "test_file": test_path,
            }

    data = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_mappings": len(mapping),
        "mappings": mapping,
    }
    out_path = gen_dir / "test_mapping.json"
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _log(job_id, f"[TESTGEN] Test mapping saved: {out_path.name} ({len(mapping)} entries)")


# ---------------------------------------------------------------------------
# Pipeline transition
# ---------------------------------------------------------------------------

async def _advance_to_test_execution(job_id: str) -> None:
    job = get_job(job_id)
    if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
        _log(job_id, "[TESTGEN] Handoff -> Phase 7 (Test Execution)")
        from test_engine.test_runner import run_test_execution  # lazy
        await run_test_execution(job_id)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_test_generation(job_id: str) -> None:
    """
    Phase 6 entry point.

    Primary path -- function-by-function:
      Loads function registry + intent registry, generates tests per function
      using INTENT descriptions (not source code), batches by source file.

    Fallback path -- whole-file:
      Used when no function registry exists. Sends all source files to Groq
      and asks for a single test file.

    On success: sets status to TEST_EXECUTED, chains to
    test_engine.test_runner.run_test_execution.
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 6 status
    job.status = JobStatus.TEST_GENERATED
    job.current_stage = "test_generated"
    update_job(job)
    _log(job_id, f"[TESTGEN] Test generation started (model: {MODEL_TEST})...")

    _groq_pkg_ok = True
    try:
        import groq as _g  # noqa: F401
    except ImportError:
        _groq_pkg_ok = False

    if not _groq_pkg_ok:
        _log(job_id, "[TESTGEN] WARNING: 'groq' package not installed. Run: pip install groq>=1.0.0 -- Skipping test generation.")
        await _advance_to_test_execution(job_id)
        return

    if not os.environ.get("GROQ_API_KEY", "").strip():
        _log(job_id, "[TESTGEN] WARNING: GROQ_API_KEY not configured. Skipping test generation.")
        await _advance_to_test_execution(job_id)
        return

    # ---- Framework defaults per language ----
    FRAMEWORK_DEFAULT = {
        "Python":     "pytest",
        "Java":       "junit",
        "JavaScript": "jest",
        "TypeScript": "jest",
        "C":          "gcc_harness",
    }

    # ---- Determine languages to generate tests for ----
    # Build a list of (lang, framework) pairs — one per detected language
    lang_framework_pairs: List[Tuple[str, str]] = []

    if job.tool_profile and job.tool_profile.languages:
        for lt in job.tool_profile.languages:
            lang_framework_pairs.append(
                (lt.language, lt.test_framework or FRAMEWORK_DEFAULT.get(lt.language, "pytest"))
            )
    elif job.languages:
        for l in job.languages:
            lang_framework_pairs.append((l, FRAMEWORK_DEFAULT.get(l, "pytest")))
    else:
        lang_framework_pairs = [("Python", "pytest")]

    # Primary language is the first one (used for fallback)
    lang, framework = lang_framework_pairs[0]

    _log(job_id, f"[TESTGEN] Languages to test: {[l for l, _ in lang_framework_pairs]}")

    root = get_extracted_path(job_id)

    # ---- Load registries ----
    meta_path = get_metadata_registry_path(job_id)
    intent_path = get_intent_registry_path(job_id)
    mismatch_path = get_mismatch_registry_path(job_id)

    registry_data = _load_json(meta_path / "functions.json")
    intent_data = _load_json(intent_path / "intents.json")
    mismatch_raw = _load_json(mismatch_path / "mismatches.json")
    mismatches = {c["function_id"]: c for c in mismatch_raw.get("comparisons", [])}

    functions = registry_data.get("functions", [])

    # ---- Fallback: no registry ----
    if not functions:
        _log(job_id, "[TESTGEN] No function registry found -- using whole-file fallback.")
        detected_fw = _detect_framework(root, lang)
        result = await _run_fallback(job_id, lang, framework, root, web_framework=detected_fw)
        if result:
            filename, code = result
            code = _sanitize_test_code(code, lang)
            if lang == "Python":
                code = _fix_python_imports(code)
            elif lang == "C":
                code = _dedup_c_test_functions(code)
            elif lang == "Java":
                code = _fix_java_test(code)
            dest = root / filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(code, encoding="utf-8")

            # Also save to generated_tests/
            gen_dest = get_generated_tests_path(job_id) / Path(filename).name
            gen_dest.parent.mkdir(parents=True, exist_ok=True)
            gen_dest.write_text(code, encoding="utf-8")

            cnt = code.count("def test_") + code.count("it(") + code.count("test(") + code.count("@Test") + code.count("void test_")
            job = get_job(job_id)
            if job:
                job.generated_test_files = job.generated_test_files + [filename]
                job.metrics.function_test_count = (job.metrics.function_test_count or 0) + cnt
                update_job(job)
            _log(job_id, f"[TESTGEN] Fallback: {filename} ({cnt} test functions)")
            print("\n" + "=" * 70)
            print(f"[TESTGEN] GENERATED TEST FILE (fallback): {filename}")
            print("=" * 70)
            print(code)
            print("=" * 70 + "\n", flush=True)
        await _advance_to_test_execution(job_id)
        return

    # ---- Generate tests for each language ----
    total_generated_files: List[str] = []
    total_test_fn_count = 0

    for lang, framework in lang_framework_pairs:
        # ---- Detect web framework for framework-aware prompts ----
        detected_fw = _detect_framework(root, lang)
        if detected_fw != "plain":
            _log(job_id, f"[TESTGEN] [{lang}] Web framework detected: {detected_fw}")

        _log(job_id, f"[TESTGEN] Target: {lang} | Framework: {framework}")

        # ---- Filter to testable functions for this language ----
        testable = [
            fn for fn in functions
            if _should_test(fn) and fn.get("language") == lang
        ]

        if not testable:
            _log(job_id, f"[TESTGEN] No testable {lang} functions found. Skipping.")
            continue

        _log(job_id, f"[TESTGEN] Function-by-function mode: {len(testable)} functions to cover.")

        # ---- Group functions by source file ----
        by_file: Dict[str, List[dict]] = defaultdict(list)
        for fn in testable:
            by_file[fn["file_path"]].append(fn)

        # ---- Find Flask app module (for fixture generation) ----
        app_module = _find_flask_app_module(root, dict(by_file)) if detected_fw == "flask" else "app"

        # ---- Generate tests per file, BATCH_SIZE functions at a time ----
        all_bodies: List[str] = []
        lang_test_fns = 0

        # ---- C multi-file: generate one test file per source file ----
        # When multiple C source files define functions with the same name,
        # including them all in one translation unit causes "multiple definition"
        # linker errors. Generate a separate test_<stem>.c per source file so
        # each file is compiled independently.
        if lang == "C" and len(by_file) > 1:
            for file_path, fns in sorted(by_file.items()):
                file_bodies: List[str] = []
                _log(job_id, f"[TESTGEN] {file_path}: {len(fns)} function(s) (per-file C mode)")
                for i in range(0, len(fns), BATCH_SIZE):
                    batch = fns[i : i + BATCH_SIZE]
                    body = await _generate_batch(
                        job_id, file_path, batch, intent_data, mismatches, lang, framework=detected_fw
                    )
                    if body.strip():
                        file_bodies.append(f"// Tests for: {file_path}\n{body}")
                        lang_test_fns += len(re.findall(r"void test_", body))

                if not file_bodies:
                    continue

                # Build imports for ONLY this source file to avoid multiple definition errors
                single_by_file = {file_path: fns}
                imports = _build_imports(lang, single_by_file, framework=detected_fw, app_module=app_module, root=root)
                final = _sanitize_test_code(_assemble(lang, imports, file_bodies), lang)
                final = _dedup_c_test_functions(final)

                stem = Path(file_path).stem
                filename = f"test_{stem}.c"

                dest = root / filename
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(final, encoding="utf-8")

                gen_dest = get_generated_tests_path(job_id) / filename
                gen_dest.parent.mkdir(parents=True, exist_ok=True)
                gen_dest.write_text(final, encoding="utf-8")

                _log(job_id, f"[TESTGEN] Generated: {filename} ({len(file_bodies)} body block(s), for {file_path})")
                print("\n" + "=" * 70)
                print(f"[TESTGEN] GENERATED TEST FILE: {filename}")
                print("=" * 70)
                print(final)
                print("=" * 70 + "\n", flush=True)

                total_generated_files.append(filename)

            total_test_fn_count += lang_test_fns
            _save_test_mapping(job_id, dict(by_file), "test_<name>.c (per-file)")
            continue  # Skip normal single-file assembly for C multi-file

        for file_path, fns in sorted(by_file.items()):
            _log(job_id, f"[TESTGEN] {file_path}: {len(fns)} function(s)")
            for i in range(0, len(fns), BATCH_SIZE):
                batch = fns[i : i + BATCH_SIZE]
                body = await _generate_batch(
                    job_id, file_path, batch, intent_data, mismatches, lang, framework=detected_fw
                )
                if body.strip():
                    comment = "//" if lang in ("C", "Java", "JavaScript", "TypeScript") else "#"
                    all_bodies.append(f"{comment} Tests for: {file_path}\n{body}")
                    lang_test_fns += len(re.findall(r"def test_|it\(|test\(|@Test|void test_", body))

        # ---- Nothing generated -- try fallback ----
        if not all_bodies:
            _log(job_id, f"[TESTGEN] [{lang}] No test bodies generated -- trying whole-file fallback.")
            result = await _run_fallback(job_id, lang, framework, root, web_framework=detected_fw)
            if result:
                filename, code = result
                code = _sanitize_test_code(code, lang)
                if lang == "Python":
                    code = _fix_python_imports(code)
                elif lang == "C":
                    code = _dedup_c_test_functions(code)
                elif lang == "Java":
                    code = _fix_java_test(code)
                dest = root / filename
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(code, encoding="utf-8")
                gen_dest = get_generated_tests_path(job_id) / Path(filename).name
                gen_dest.parent.mkdir(parents=True, exist_ok=True)
                gen_dest.write_text(code, encoding="utf-8")
                cnt = code.count("def test_") + code.count("it(") + code.count("test(") + code.count("@Test") + code.count("void test_")
                total_generated_files.append(filename)
                total_test_fn_count += cnt
                _log(job_id, f"[TESTGEN] [{lang}] Fallback: {filename} ({cnt} test functions)")
            continue

        # ---- Assemble final test file for this language ----
        imports = _build_imports(lang, dict(by_file), framework=detected_fw, app_module=app_module, root=root)
        final = _sanitize_test_code(_assemble(lang, imports, all_bodies), lang)
        if lang == "Python":
            final = _fix_python_imports(final)
        elif lang == "C":
            final = _dedup_c_test_functions(final)
        elif lang == "Java":
            final = _fix_java_test(final)
        filename = _default_test_path(lang)

        dest = root / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(final, encoding="utf-8")

        # Also save to generated_tests/
        gen_dest = get_generated_tests_path(job_id) / Path(filename).name
        gen_dest.parent.mkdir(parents=True, exist_ok=True)
        gen_dest.write_text(final, encoding="utf-8")

        _log(job_id, (
            f"[TESTGEN] Generated: {filename} "
            f"({len(final.splitlines())} lines, {lang_test_fns} test functions, "
            f"{len(testable)} source functions covered)"
        ))

        print("\n" + "=" * 70)
        print(f"[TESTGEN] GENERATED TEST FILE: {filename}")
        print("=" * 70)
        print(final)
        print("=" * 70 + "\n", flush=True)

        # ---- Save test mapping ----
        _save_test_mapping(job_id, dict(by_file), filename)

        # ---- Count mismatches covered ----
        mismatch_covered = sum(
            1 for fn in testable
            if mismatches.get(fn.get("function_id", ""), {}).get("has_mismatch")
        )
        if mismatch_covered:
            _log(job_id, f"[TESTGEN] [{lang}] {mismatch_covered} functions with intent mismatches included.")

        total_generated_files.append(filename)
        total_test_fn_count += lang_test_fns

    # ---- Persist totals to job ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    for fname in total_generated_files:
        if fname not in job.generated_test_files:
            job.generated_test_files = job.generated_test_files + [fname]
    job.metrics.function_test_count = (job.metrics.function_test_count or 0) + total_test_fn_count
    update_job(job)

    _log(job_id, f"[TESTGEN] {total_test_fn_count} test functions generated across {len(total_generated_files)} file(s)")

    # ---- Advance to test execution ----
    await _advance_to_test_execution(job_id)
