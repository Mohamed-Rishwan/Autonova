"""
Mismatch Registry - Storage helpers for mismatch_registry/mismatches.json.

Provides simple load/save operations for the mismatch report file.
"""

import json
from pathlib import Path
from typing import Optional

from models.function import MismatchReport, BehaviorComparison
from services.workspace import get_mismatch_registry_path


def save_mismatch_report(job_id: str, report: MismatchReport) -> Path:
    """
    Save the MismatchReport to mismatch_registry/mismatches.json.

    Returns the path to the saved file.
    """
    registry_dir = get_mismatch_registry_path(job_id)
    registry_dir.mkdir(parents=True, exist_ok=True)
    file_path = registry_dir / "mismatches.json"
    file_path.write_text(
        json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return file_path


def load_mismatch_report(job_id: str) -> Optional[MismatchReport]:
    """
    Load the MismatchReport from mismatch_registry/mismatches.json.

    Returns None if the file does not exist or is malformed.
    """
    file_path = get_mismatch_registry_path(job_id) / "mismatches.json"
    if not file_path.exists():
        return None
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return MismatchReport(**data)
    except Exception:
        return None


def get_comparison(job_id: str, function_id: str) -> Optional[BehaviorComparison]:
    """
    Get a single BehaviorComparison by function_id.

    Returns None if not found.
    """
    report = load_mismatch_report(job_id)
    if report is None:
        return None
    for comp in report.comparisons:
        if comp.function_id == function_id:
            return comp
    return None
