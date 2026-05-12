"""
Behavior Registry - Storage helpers for behavior_registry/behaviors.json.

Provides simple load/save operations for the behavior registry file.
"""

import json
from pathlib import Path
from typing import Optional

from models.function import BehaviorRegistry, FunctionBehavior
from services.workspace import get_behavior_registry_path


def save_behavior_registry(job_id: str, registry: BehaviorRegistry) -> Path:
    """
    Save the BehaviorRegistry to behavior_registry/behaviors.json.

    Returns the path to the saved file.
    """
    registry_dir = get_behavior_registry_path(job_id)
    registry_dir.mkdir(parents=True, exist_ok=True)
    file_path = registry_dir / "behaviors.json"
    file_path.write_text(
        json.dumps(registry.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return file_path


def load_behavior_registry(job_id: str) -> Optional[BehaviorRegistry]:
    """
    Load the BehaviorRegistry from behavior_registry/behaviors.json.

    Returns None if the file does not exist or is malformed.
    """
    file_path = get_behavior_registry_path(job_id) / "behaviors.json"
    if not file_path.exists():
        return None
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return BehaviorRegistry(**data)
    except Exception:
        return None


def get_behavior(job_id: str, function_id: str) -> Optional[FunctionBehavior]:
    """
    Get a single FunctionBehavior by function_id.

    Returns None if not found.
    """
    registry = load_behavior_registry(job_id)
    if registry is None:
        return None
    return registry.behaviors.get(function_id)


def upsert_behavior(job_id: str, behavior: FunctionBehavior) -> None:
    """
    Insert or update a single FunctionBehavior in the registry.
    """
    registry = load_behavior_registry(job_id)
    if registry is None:
        registry = BehaviorRegistry(job_id=job_id)
    registry.behaviors[behavior.function_id] = behavior
    save_behavior_registry(job_id, registry)
