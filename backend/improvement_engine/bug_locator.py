"""
Bug Locator for AUTONOVA Improvement Engine.

Identifies failing functions by mapping failing test names
back to source functions using regex pattern matching.
"""

import re
from typing import Dict, List


def locate_failing_functions(
    test_output: str,
    functions: List[dict],
) -> List[dict]:
    """
    Map failing test names in the output back to their source functions.

    Supports:
      pytest  -- FAILED tests/test_generated.py::test_add_normal
      Jest    -- FAIL __tests__/generated.test.js  (then bullet describe > test name)
      JUnit   -- Tests run: N, Failures: N ... test method names
      C       -- Assertion failed in test_xxx

    Args:
        test_output: Raw combined stdout+stderr from the test runner.
        functions:   List of function metadata dicts from the function registry.

    Returns:
        List of function dicts that are identified as failing.
    """
    failed_names = _extract_failed_test_names(test_output)

    if not failed_names:
        return []

    fn_by_name: Dict[str, dict] = {fn["name"]: fn for fn in functions if fn.get("name")}

    identified: List[dict] = []
    for test_name in failed_names:
        fn = _match_test_to_function(test_name, fn_by_name)
        if fn and fn not in identified:
            identified.append(fn)

    return identified


def _extract_failed_test_names(output: str) -> List[str]:
    """
    Extract all failing test function/method names from test output.
    Returns a deduplicated list of test names.
    """
    names: List[str] = []

    # pytest: FAILED path::test_name  or  FAILED path::ClassName::test_name
    for m in re.finditer(r"FAILED\s+\S+::(?:\w+::)?(\w+)", output):
        names.append(m.group(1))

    # pytest: ERROR path::test_name
    for m in re.finditer(r"ERROR\s+\S+::(?:\w+::)?(\w+)", output):
        names.append(m.group(1))

    # Jest: "● test description" or "✕ test description" or "× test name"
    # Also: "FAIL __tests__/file.test.js" lines + indented test names
    for m in re.finditer(r"[●✕×*]\s+(\w+)", output):
        names.append(m.group(1))

    # Jest: "FAIL" followed by test file path, then indented failing test names
    for m in re.finditer(r"(?:FAIL|✕)\s+.*?>\s+(\w+)", output):
        names.append(m.group(1))

    # JUnit: method names in failure output
    for m in re.finditer(r"(?:FAIL|ERROR).*?(\w+)\s*\(", output):
        names.append(m.group(1))

    # C assert: old-style assertion messages
    for m in re.finditer(r"Assertion.*?failed.*?(?:in\s+)?(test_\w+)", output, re.IGNORECASE):
        names.append(m.group(1))

    # C CHECK macro harness: "FAILED: test_name (N checks)"
    for m in re.finditer(r"^FAILED:\s+(test_\w+)", output, re.MULTILINE):
        names.append(m.group(1))

    # Deduplicate while preserving order
    seen: set = set()
    unique: List[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            unique.append(n)

    return unique


def _match_test_to_function(test_name: str, fn_by_name: Dict[str, dict]) -> dict | None:
    """
    Try to match a test function name back to a source function.

    Strategy:
      1. Strip test_ prefix
      2. Try progressively shorter suffixes by removing trailing _word segments
      e.g. test_calculate_discount_edge -> calculate_discount -> calculate
    """
    # Strip common test prefixes
    candidate = re.sub(r"^(?:test_|should|it_)", "", test_name.strip())

    while candidate:
        if candidate in fn_by_name:
            return fn_by_name[candidate]

        # Also try camelCase -> snake_case conversion for Java/JS tests
        snake = _camel_to_snake(candidate)
        if snake != candidate and snake in fn_by_name:
            return fn_by_name[snake]

        # Remove trailing _word segment
        parts = candidate.rsplit("_", 1)
        if len(parts) < 2:
            break
        candidate = parts[0]

    return None


def _camel_to_snake(name: str) -> str:
    """Convert camelCase or PascalCase to snake_case."""
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s1).lower()


def get_failing_file_paths(failing_fns: List[dict]) -> List[str]:
    """Extract unique source file paths from a list of failing function dicts."""
    paths: List[str] = []
    for fn in failing_fns:
        fp = fn.get("file_path", "")
        if fp and fp not in paths:
            paths.append(fp)
    return paths
