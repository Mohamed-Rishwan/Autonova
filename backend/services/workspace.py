"""
Workspace management per CLAUDE.md Section 5.

Each uploaded project gets an isolated workspace:
  workspace/
    input_project/
    ast_cache/
    metadata_registry/
    intent_registry/
    behavior_registry/
    mismatch_registry/
    generated_tests/
    execution_results/
    improvement_iterations/
    reports/
    final_project/
    logs/
"""

import os
import shutil
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"


def create_workspace(job_id: str) -> Path:
    job_ws = WORKSPACE_ROOT / job_id
    subdirs = [
        "input_staging",   # raw uploaded files land here
        "input_project",   # processed/extracted source files live here
        "ast_cache",
        "metadata_registry",
        "intent_registry",
        "behavior_registry",
        "mismatch_registry",
        "generated_tests",
        "execution_results",
        "improvement_iterations",
        "reports",
        "final_project",
        "logs",
    ]
    for sub in subdirs:
        (job_ws / sub).mkdir(parents=True, exist_ok=True)
    return job_ws


def get_workspace_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id


def get_input_path(job_id: str) -> Path:
    """Raw upload staging area — uploaded files land here before ingestion."""
    return WORKSPACE_ROOT / job_id / "input_staging"


def get_extracted_path(job_id: str) -> Path:
    """Processed source directory — after ingestion, clean source lives here."""
    return WORKSPACE_ROOT / job_id / "input_project"


def get_ast_cache_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "ast_cache"


def get_metadata_registry_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "metadata_registry"


def get_intent_registry_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "intent_registry"


def get_behavior_registry_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "behavior_registry"


def get_mismatch_registry_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "mismatch_registry"


def get_generated_tests_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "generated_tests"


def get_execution_results_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "execution_results"


def get_iterations_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "improvement_iterations"


def get_reports_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "reports"


def get_final_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "final_project"


def get_function_registry_path(job_id: str) -> Path:
    p = WORKSPACE_ROOT / job_id / "function_registry"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_documentation_path(job_id: str) -> Path:
    p = WORKSPACE_ROOT / job_id / "documentation"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_logs_path(job_id: str) -> Path:
    return WORKSPACE_ROOT / job_id / "logs"


def append_log(job_id: str, message: str) -> None:
    log_file = get_logs_path(job_id) / "pipeline.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(message + "\n")


def read_logs(job_id: str, max_lines: int = 200) -> list[str]:
    log_file = get_logs_path(job_id) / "pipeline.log"
    if not log_file.exists():
        return []
    with open(log_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    return [line.rstrip() for line in lines[-max_lines:]]


def delete_workspace(job_id: str) -> None:
    job_ws = WORKSPACE_ROOT / job_id
    if job_ws.exists():
        shutil.rmtree(job_ws)
