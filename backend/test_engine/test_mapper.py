"""
Test mapping helpers for AUTONOVA.

Maps functions to their generated test files.
Used by test_generator and test_runner to track which
functions have test coverage.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

from services.workspace import get_generated_tests_path


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

class TestMapping:
    """One function-to-test mapping entry."""

    def __init__(
        self,
        function_id: str = "",
        source_file: str = "",
        function_name: str = "",
        class_name: str = "",
        test_file: str = "",
    ):
        self.function_id = function_id
        self.source_file = source_file
        self.function_name = function_name
        self.class_name = class_name
        self.test_file = test_file

    def to_dict(self) -> dict:
        return {
            "function_id": self.function_id,
            "source_file": self.source_file,
            "function_name": self.function_name,
            "class_name": self.class_name,
            "test_file": self.test_file,
        }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def map_function_to_tests(
    function_id: str,
    source_file: str,
    function_name: str,
    class_name: str,
    test_file: str,
) -> TestMapping:
    """Create a TestMapping entry for a single function."""
    return TestMapping(
        function_id=function_id,
        source_file=source_file,
        function_name=function_name,
        class_name=class_name,
        test_file=test_file,
    )


def get_test_mapping(job_id: str) -> Dict[str, TestMapping]:
    """
    Load the test mapping from generated_tests/test_mapping.json.

    Returns a dict keyed by function_id -> TestMapping.
    Returns empty dict if file does not exist or cannot be parsed.
    """
    mapping_path = get_generated_tests_path(job_id) / "test_mapping.json"
    if not mapping_path.exists():
        return {}

    try:
        data = json.loads(mapping_path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    result: Dict[str, TestMapping] = {}
    for fn_id, entry in data.get("mappings", {}).items():
        result[fn_id] = TestMapping(
            function_id=fn_id,
            source_file=entry.get("source_file", ""),
            function_name=entry.get("function_name", ""),
            class_name=entry.get("class_name", ""),
            test_file=entry.get("test_file", ""),
        )
    return result


def save_test_mapping(job_id: str, mappings: Dict[str, TestMapping]) -> None:
    """Persist test mappings to generated_tests/test_mapping.json."""
    from datetime import datetime, timezone

    gen_dir = get_generated_tests_path(job_id)
    gen_dir.mkdir(parents=True, exist_ok=True)

    data = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_mappings": len(mappings),
        "mappings": {
            fn_id: m.to_dict() for fn_id, m in mappings.items()
        },
    }

    out_path = gen_dir / "test_mapping.json"
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_functions_for_test_file(job_id: str, test_file: str) -> List[str]:
    """Return a list of function_ids that map to the given test file."""
    mapping = get_test_mapping(job_id)
    return [
        fn_id for fn_id, m in mapping.items()
        if m.test_file == test_file
    ]


def get_test_file_for_function(job_id: str, function_id: str) -> Optional[str]:
    """Return the test file path for a given function_id, or None."""
    mapping = get_test_mapping(job_id)
    entry = mapping.get(function_id)
    return entry.test_file if entry else None
