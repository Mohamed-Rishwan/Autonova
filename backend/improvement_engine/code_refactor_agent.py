"""
Code Refactoring Agent for AUTONOVA Improvement Engine.

Builds prompts for code fixes, calls Groq (MODEL_REFACTOR = llama-3.3-70b-versatile),
parses MODIFIED_FILE blocks from LLM response, and applies changes.
"""

import os
import re
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

from ai_engine.llm_client import MAX_PROMPT_CHARS, MAX_FILE_CHARS, MAX_OUTPUT_TOKENS, groq_chat
from ai_engine.model_router import MODEL_REFACTOR
from services.workspace import append_log


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}


def _iter_files_safe(root: Path) -> Generator[Path, None, None]:
    """Safely iterate files under root, skipping SKIP_DIRS."""
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue

LANG_EXTS = {
    "Python":     {".py"},
    "Java":       {".java"},
    "JavaScript": {".js", ".jsx", ".mjs"},
    "TypeScript": {".ts", ".tsx"},
    "C":          {".c", ".h"},
}


def _is_test_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or path.parent.name.lower() in {"test", "tests", "__tests__", "spec"}
    )


# ---------------------------------------------------------------------------
# File collectors
# ---------------------------------------------------------------------------

def _truncation_comment(lang: str) -> str:
    """Return a language-appropriate truncation marker comment."""
    if lang == "Python":
        return "\n# ... (truncated)"
    return "\n// ... (truncated)"


def collect_source_files(
    root: Path, lang: str, max_chars: int = MAX_PROMPT_CHARS
) -> List[Tuple[str, str]]:
    """Collect non-test source files up to max_chars total."""
    exts = LANG_EXTS.get(lang, {".py"})
    files: List[Tuple[str, str]] = []
    total = 0

    for f in sorted(_iter_files_safe(root)):
        if f.suffix not in exts:
            continue
        if _is_test_file(f):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not content.strip():
            continue
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + _truncation_comment(lang)

        rel = str(f.relative_to(root)).replace("\\", "/")
        files.append((rel, content))
        total += len(content)
        if total >= max_chars:
            break

    return files


def collect_test_files(
    root: Path, lang: str, max_files: int = 5
) -> List[Tuple[str, str]]:
    """Collect test files so the LLM knows what tests expect."""
    exts = LANG_EXTS.get(lang, {".py"})
    results: List[Tuple[str, str]] = []
    for f in sorted(_iter_files_safe(root)):
        if f.suffix not in exts:
            continue
        if not _is_test_file(f):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
            if not content.strip():
                continue
            if len(content) > MAX_FILE_CHARS:
                content = content[:MAX_FILE_CHARS] + _truncation_comment(lang)
            rel = str(f.relative_to(root)).replace("\\", "/")
            results.append((rel, content))
        except Exception:
            continue
        if len(results) >= max_files:
            break
    return results


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------

def classify_failure(output: str) -> str:
    """
    Classify the primary type of test failure.
    Returns: 'import_error' | 'build_error' | 'assertion_error' | 'no_tests' | 'unknown'
    """
    low = output.lower()
    if any(kw in low for kw in (
        "importerror", "modulenotfounderror", "cannot import",
        "no module named", "nameerror", "attributeerror",
    )):
        return "import_error"
    if any(kw in low for kw in (
        "syntaxerror", "build failed", "compilation failed",
        "compileerror", "cannot find symbol",
        "invalid preprocessing directive", "implicit declaration",
        "undeclared", "error:", "linker error",
    )):
        return "build_error"
    if "no tests ran" in low or "collected 0 items" in low or "no tests found" in low:
        return "no_tests"
    if any(kw in low for kw in (
        "assertionerror", "assert ", "expected", "received",
        "failed: test_",   # C CHECK harness: "FAILED: test_name (N checks)"
        "fail: ",          # C CHECK harness: "  FAIL: expr (line N)"
    )):
        return "assertion_error"
    return "unknown"


def extract_failure_summary(lang: str, output: str, max_lines: int = 100) -> str:
    """Pull the most diagnostic lines from test output."""
    lines = output.splitlines()

    if lang == "Python":
        relevant: List[str] = []
        for i, line in enumerate(lines):
            if any(kw in line for kw in (
                "FAILED", "ERROR", "AssertionError", "ImportError",
                "ModuleNotFoundError", "NameError", "AttributeError",
                "assert ", "Exception", "Traceback",
            )):
                start = max(0, i - 2)
                end = min(len(lines), i + 10)
                relevant.extend(lines[start:end])
                relevant.append("---")
        tail = lines[-40:]
        combined = relevant + ["=== SUMMARY ==="] + tail
        seen: set = set()
        deduped = []
        for l in combined:
            if l not in seen:
                seen.add(l)
                deduped.append(l)
        return "\n".join(deduped[:max_lines])

    if lang == "Java":
        relevant = [l for l in lines if any(
            kw in l for kw in ("FAIL", "ERROR", "Exception", "Tests run",
                               "expected", "but was", "cannot find symbol", "BUILD FAILURE")
        )]
        return "\n".join((relevant or lines[-60:])[:max_lines])

    if lang in ("JavaScript", "TypeScript"):
        relevant = []
        for i, line in enumerate(lines):
            if any(kw in line for kw in ("FAIL", "expect(", "Expected", "Received",
                                          "Cannot find", "SyntaxError", "Error:")):
                start = max(0, i - 1)
                end = min(len(lines), i + 10)
                relevant.extend(lines[start:end])
                relevant.append("---")
        return "\n".join((relevant or lines[-60:])[:max_lines])

    # C / fallback
    return "\n".join(lines[-max_lines:])


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def build_fix_system_prompt(lang: str, failure_type: str = "unknown", iteration: int = 1) -> str:
    """Build the system prompt for code refactoring based on failure type."""
    ext_map = {
        "Python": "python", "Java": "java",
        "JavaScript": "javascript", "TypeScript": "typescript", "C": "c",
    }
    ext = ext_map.get(lang, "python")
    delim = "#" if lang == "Python" else "//"

    if failure_type == "import_error":
        strategy = (
            "FAILURE TYPE: Import / Module Not Found / Name Error\n"
            "The tests cannot start because an import fails or a name is not defined.\n"
            "STEPS:\n"
            "1. Read the TEST FILES carefully -- note every import and what names they use.\n"
            "2. Ensure those exact names (classes, functions, variables) EXIST in the source files.\n"
            "3. If the source file is missing the name, ADD IT.\n"
            "4. If a test file has a NameError, ADD the required import line to the top of the test file.\n"
            "5. If a test file imports from a wrong module path, fix the test import line.\n"
            "6. Do NOT remove or rename things that tests import."
        )
    elif failure_type == "build_error":
        strategy = (
            "FAILURE TYPE: Build / Syntax / Compilation Error\n"
            "The project fails to compile or has syntax errors.\n"
            "STEPS:\n"
            "1. Find and fix all syntax errors in source AND test files.\n"
            "2. For C: if the test file has invalid preprocessing directives, correctly fix them. "
            "NEVER USE `gets()`, always use `fgets(variable, size, stdin)`. Fix any deprecated C functions causing compiler errors.\n"
            "3. For Java: Fix all syntax errors in GeneratedTest.java and ensure the Maven project class matches the file name.\n"
            "4. Ensure all required dependencies are declared.\n"
            "5. Ensure all files that other files import actually exist.\n"
            "NOTE: For C/Java build errors you ARE allowed to fix the test file structure "
            "(includes, forward declarations, preprocessor fixes, class names) -- not just source files."
        )
    elif failure_type == "no_tests":
        strategy = (
            "FAILURE TYPE: No Tests Collected\n"
            "The test runner found 0 tests.\n"
            "STEPS:\n"
            "1. Ensure test files follow naming conventions (test_*.py for pytest).\n"
            "2. Fix any import errors that prevent test collection.\n"
            "3. Make sure all names the tests import exist in source files."
        )
    else:
        strategy = (
            "FAILURE TYPE: Test Assertion Failures\n"
            "Tests run but produce wrong results.\n"
            "STEPS:\n"
            "1. Read each test carefully to understand the EXACT expected behavior.\n"
            "2. Fix the source code logic to return what the assertions expect.\n"
            "3. If a function is missing, implement it.\n"
            "4. If return values are wrong, fix the logic."
        )

    return f"""You are an expert {lang} software engineer. Your ONLY goal is to make ALL failing tests pass.

{strategy}

3. Fix **everything** necessary so the tests pass fully without regression.
4. **URGENT DEADLINE:** You are currently on Iteration {iteration}. You MUST write perfect, flawlessly passing code and fully stabilize the test suite by Iteration 17 at the absolute latest. You have {max(0, 17 - iteration)} iterations left to achieve 100% pass rate. Do NOT waste time making partial fixes. Be extremely aggressive and comprehensive.
5. If you do not have confidence in a `test_*.py` file, you may fix it too.

**CRITICAL RULES**:
- Read the TEST FILES first -- they define exactly what the source code must do
- Fix SOURCE files to satisfy what tests import and assert
- You MAY add or fix IMPORT lines in test files if you encounter a NameError or ImportError
- Do NOT change test logic, test assertions, or test structure
- Every class, function, or variable a test imports MUST exist in the source
- Return ONLY MODIFIED_FILE blocks -- no explanation text, no reasoning, no preamble
- SYNTAX MUST BE FLAWLESS: Any syntax error, missing brace, typo, or type mismatch will break the pipeline.
- STRICT NO-HALLUCINATION POLICY: Do NOT hallucinate variables, methods, or assumptions. Use only what is defined.
- CRITICAL ANTI-LAZINESS RULE: NEVER truncate files. NEVER output comments like "... (rest of the file remains the same)". You MUST output the ENTIRE file contents from the very first line to the very last line, even if you only change a single character! If you truncate a file, you will delete the tests and the pipeline WILL CRASH.

Format for each changed file:
{delim} MODIFIED_FILE: relative/path/to/file
```{ext}
<complete file content -- not truncated>
```

Use one block per file. If multiple files need changes, use multiple blocks.
If absolutely nothing can be changed to help, respond with: NO_CHANGES_NEEDED"""


def build_fix_user_prompt(
    iteration: int,
    lang: str,
    failure_type: str,
    failure_summary: str,
    source_files: List[Tuple[str, str]],
    test_files: List[Tuple[str, str]],
    failing_fns: Optional[List[dict]] = None,
    regression_warning: bool = False,
) -> str:
    """Build the user prompt with context for code refactoring."""
    parts = [f"## Iteration {iteration} -- Fix failing tests\n"]

    if regression_warning:
        parts.append("## CRITICAL WARNING\nYOUR PREVIOUS ATTEMPT CAUSED A MASSIVE REGRESSION AND BROKE THE PIPELINE. The files have been reverted to their previous state. You MUST try a COMPLETELY DIFFERENT approach to fix the errors below, or respond with NO_CHANGES_NEEDED if you cannot fix it safely without breaking other things.\n")

    if failing_fns:
        parts.append("## IDENTIFIED FAILING FUNCTIONS (prioritize fixing these)\n")
        for fn in failing_fns:
            name = fn.get("name", "")
            file_path = fn.get("file_path", "")
            params = fn.get("parameters", [])
            param_str = ", ".join(p.get("name", "") for p in params)
            snippet = fn.get("source_snippet", "")[:400]
            class_name = fn.get("class_name", "")
            qualified = f"{class_name}.{name}" if class_name else name
            parts.append(f"**`{qualified}({param_str})`** in `{file_path}`")
            if snippet:
                parts.append(f"```\n{snippet}\n```")
        parts.append("")

    if test_files:
        parts.append("## TEST FILES (read these carefully -- make ALL of them pass)\n")
        for rel, content in test_files:
            parts.append(f"### {rel}\n```\n{content}\n```\n")

    parts.append("## SOURCE FILES (fix these to satisfy the tests above)\n")
    for rel, content in source_files:
        parts.append(f"### {rel}\n```\n{content}\n```\n")

    parts.append(f"## FAILURE OUTPUT ({failure_type})\n```\n{failure_summary}\n```\n")
    parts.append(
        "Now fix the source files (and test imports only if needed) "
        "so that EVERY test passes. Return MODIFIED_FILE blocks."
    )
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------

def parse_modifications(response: str) -> List[Tuple[str, str]]:
    """
    Extract [(filename, code)] from the LLM response.
    Matches both  # MODIFIED_FILE:  and  // MODIFIED_FILE:  prefixes.
    """
    pattern = r'(?:#|//)\s*MODIFIED_FILE:\s*(\S+)\s*\n```[\w]*\n(.*?)```'
    results = []
    for m in re.finditer(pattern, response, re.DOTALL):
        filename = m.group(1).strip()
        code = m.group(2).strip()
        results.append((filename, code))
    return results


def _get_exported_names(source_code: str, lang: str) -> set:
    """Extract top-level function/class names defined in source code."""
    names: set = set()
    if lang == "Python":
        for m in re.finditer(r'^(?:def|class)\s+(\w+)', source_code, re.MULTILINE):
            names.add(m.group(1))
    elif lang == "Java":
        for m in re.finditer(r'(?:public|protected|private)?\s+(?:static\s+)?[\w<>[\]]+\s+(\w+)\s*\(', source_code):
            names.add(m.group(1))
    elif lang in ("JavaScript", "TypeScript"):
        for m in re.finditer(
            r'(?:export\s+)?(?:function|class|const|let|var)\s+(\w+)', source_code
        ):
            names.add(m.group(1))
    return names


def _fix_python_test_imports(test_code: str, workspace: Path) -> str:
    """
    For Python test files: verify each 'from X import A, B' statement and
    remove names that don't actually exist in the source file X.
    This prevents ImportError from the LLM hallucinating function names.
    """
    lines = test_code.splitlines()
    fixed_lines = []
    for line in lines:
        m = re.match(r'^(from\s+([\w.]+)\s+import\s+)(.+)$', line.strip())
        if not m:
            fixed_lines.append(line)
            continue

        prefix = m.group(1)
        module_path = m.group(2)  # e.g. "app_routes" or "utils.helpers"
        names_str = m.group(3)    # e.g. "add, subtract, validate"

        # Resolve module to a file path
        rel_path = module_path.replace(".", "/") + ".py"
        src_file = workspace / rel_path
        if not src_file.exists():
            # Module file not found — keep the line as-is (maybe it's a stdlib/3rd-party)
            fixed_lines.append(line)
            continue

        try:
            src_content = src_file.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            fixed_lines.append(line)
            continue

        exported = _get_exported_names(src_content, "Python")
        if not exported:
            # Can't determine names — keep as-is
            fixed_lines.append(line)
            continue

        # Parse requested names (handle parenthesized multi-line imports too)
        requested = [n.strip().rstrip(",").strip("()") for n in names_str.split(",")]
        # Only keep names that actually exist in the source
        truly_valid = [n for n in requested if n and n in exported]

        if not truly_valid:
            # No valid names — drop this import entirely (LLM hallucinated)
            continue
        elif len(truly_valid) == len(requested):
            # All names valid — keep original line
            fixed_lines.append(line)
        else:
            # Partial — rewrite with only valid names
            indent = len(line) - len(line.lstrip())
            fixed_lines.append(" " * indent + prefix + ", ".join(truly_valid))
    return "\n".join(fixed_lines)


# ---------------------------------------------------------------------------
# Change applicator
# ---------------------------------------------------------------------------

def apply_changes(workspace: Path, changes: List[Tuple[str, str]]) -> int:
    """Write modified files to workspace. Returns count of files written."""
    count = 0
    ws_resolved = workspace.resolve()
    for rel_path, code in changes:
        # Safety: reject absolute paths and path traversal
        # Use resolve() to catch all traversal patterns including ./../../
        norm = rel_path.replace("\\", "/")
        if norm.startswith("/") or ".." in norm:
            continue
        dest = (workspace / rel_path).resolve()
        # Verify the resolved path is within the workspace
        if not str(dest).startswith(str(ws_resolved)):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(code, encoding="utf-8")
        count += 1
    return count


# ---------------------------------------------------------------------------
# Main refactoring call
# ---------------------------------------------------------------------------

async def generate_code_fixes(
    job_id: str,
    iteration: int,
    lang: str,
    failure_output: str,
    workspace: Path,
    failing_fns: Optional[List[dict]] = None,
    log_fn=None,
    regression_warning: bool = False,
) -> List[Tuple[str, str]]:
    """
    Call Groq (MODEL_REFACTOR) to generate code fixes.

    Args:
        job_id:         Job identifier.
        iteration:      Current improvement iteration number.
        lang:           Primary programming language.
        failure_output: Raw test output containing failure details.
        workspace:      Path to extracted project root.
        failing_fns:    Optional list of identified failing function dicts.
        log_fn:         Logging function (job_id, msg) -> None.

    Returns:
        List of (relative_path, new_code) tuples, or [] on failure / no changes.
    """
    _log = log_fn or (lambda jid, msg: append_log(jid, msg))

    source_files = collect_source_files(workspace, lang)
    test_files = collect_test_files(workspace, lang)

    if not source_files and not test_files:
        _log(job_id, "[REFACTOR] No source or test files found.")
        return []

    failure_type = classify_failure(failure_output)
    failure_summary = extract_failure_summary(lang, failure_output)

    _log(job_id, (
        f"[REFACTOR] Context: {len(source_files)} source file(s), "
        f"{len(test_files)} test file(s), failure_type={failure_type}"
    ))

    sys_p = build_fix_system_prompt(lang, failure_type, iteration)
    user_p = build_fix_user_prompt(
        iteration, lang, failure_type, failure_summary,
        source_files, test_files, failing_fns, regression_warning,
    )

    try:
        response_text, tokens = await groq_chat(
            messages=[
                {"role": "system", "content": sys_p},
                {"role": "user",   "content": user_p},
            ],
            job_id=job_id,
            log_fn=_log,
            max_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.1,
            model=MODEL_REFACTOR,
        )
        _log(job_id, f"[REFACTOR] Groq response ({tokens} tokens, model={MODEL_REFACTOR})")

        if "NO_CHANGES_NEEDED" in response_text:
            _log(job_id, "[REFACTOR] LLM indicates no code changes needed")
            return []

        changes = parse_modifications(response_text)
        if changes:
            # Post-process Python test files: remove hallucinated import names
            if lang == "Python":
                validated: List[Tuple[str, str]] = []
                for path, code in changes:
                    if _is_test_file(Path(path)):
                        code = _fix_python_test_imports(code, workspace)
                    validated.append((path, code))
                changes = validated

            _log(job_id, f"[REFACTOR] Parsed {len(changes)} file change(s): "
                 f"{', '.join(p for p, _ in changes)}")
        else:
            _log(job_id, "[REFACTOR] No MODIFIED_FILE blocks found in response.")
        return changes

    except Exception as exc:
        _log(job_id, f"[REFACTOR] Groq API error: {exc}")
        return []
