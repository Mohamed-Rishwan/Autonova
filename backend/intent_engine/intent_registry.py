"""
Intent Registry - Storage helpers for intent_registry/intents.json.

Provides simple load/save operations for the intent registry file.
"""

import json
from pathlib import Path
from typing import Optional

from models.function import IntentRegistry, FunctionIntent
from services.workspace import get_intent_registry_path


def save_intent_registry(job_id: str, registry: IntentRegistry) -> Path:
    """
    Save the IntentRegistry to intent_registry/intents.json.

    Returns the path to the saved file.
    """
    registry_dir = get_intent_registry_path(job_id)
    registry_dir.mkdir(parents=True, exist_ok=True)
    file_path = registry_dir / "intents.json"
    file_path.write_text(
        json.dumps(registry.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return file_path


def load_intent_registry(job_id: str) -> Optional[IntentRegistry]:
    """
    Load the IntentRegistry from intent_registry/intents.json.

    Returns None if the file does not exist or is malformed.
    """
    file_path = get_intent_registry_path(job_id) / "intents.json"
    if not file_path.exists():
        return None
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return IntentRegistry(**data)
    except Exception:
        return None


def get_intent(job_id: str, function_id: str) -> Optional[FunctionIntent]:
    """
    Get a single FunctionIntent by function_id.

    Returns None if not found.
    """
    registry = load_intent_registry(job_id)
    if registry is None:
        return None
    return registry.intents.get(function_id)


def upsert_intent(job_id: str, intent: FunctionIntent) -> None:
    """
    Insert or update a single FunctionIntent in the registry.
    """
    registry = load_intent_registry(job_id)
    if registry is None:
        registry = IntentRegistry(job_id=job_id)
    registry.intents[intent.function_id] = intent
    save_intent_registry(job_id, registry)
