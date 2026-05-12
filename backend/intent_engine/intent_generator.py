"""
Phase 3 - Intent Generation

Uses Llama 3.3 70B via groq_chat to generate semantic intent for functions.

Optimization: 1 LLM call per FILE (batches all functions from the same file
into a single prompt). This minimizes API calls and token usage.

Loads function registry from metadata_registry/functions.json, generates
intent for each function, and saves results to intent_registry/intents.json.

On success, sets status to BEHAVIOR_ANALYZED and chains to Phase 4
(behavior_engine.behavior_extractor.run_behavior_extraction).
"""

import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from models.job import get_job, update_job, JobStatus
from models.function import (
    FunctionMetadata, FunctionRegistry, FunctionIntent, IntentRegistry,
)
from services.workspace import (
    get_metadata_registry_path,
    get_intent_registry_path,
    append_log,
)
from ai_engine.llm_client import groq_chat, MAX_OUTPUT_TOKENS
from ai_engine.model_router import MODEL_INTENT
from intent_engine.intent_registry import save_intent_registry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _fail(job_id: str, reason: str) -> None:
    job = get_job(job_id)
    if job:
        job.status = JobStatus.FAILED
        job.current_stage = "failed"
        job.error_message = reason
        update_job(job)
    _log(job_id, f"[ERROR] {reason}")


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

def _build_intent_prompt(functions: List[FunctionMetadata]) -> str:
    """
    Build a prompt asking the LLM to generate intent for a batch of
    functions from the same file. The prompt includes function signatures
    (NOT full implementation) to focus on developer intent.
    """
    func_descriptions = []
    for fn in functions:
        params_str = ", ".join(
            f"{p.name}: {p.type_hint}" if p.type_hint else p.name
            for p in fn.parameters
        )
        sig = f"{fn.name}({params_str})"
        if fn.return_type:
            sig += f" -> {fn.return_type}"

        desc = f"- Function: {sig}\n"
        if fn.class_name:
            desc += f"  Class: {fn.class_name}\n"
        if fn.docstring:
            desc += f"  Docstring: {fn.docstring[:300]}\n"
        if fn.decorators:
            desc += f"  Decorators: {', '.join(fn.decorators)}\n"
        desc += f"  Language: {fn.language}\n"
        desc += f"  ID: {fn.function_id}\n"
        # Include a trimmed snippet for context
        snippet = fn.source_snippet[:500] if fn.source_snippet else ""
        if snippet:
            desc += f"  Code snippet:\n    {snippet}\n"

        func_descriptions.append(desc)

    functions_block = "\n".join(func_descriptions)

    return f"""You are a code analysis AI. Analyze the following functions and determine the DEVELOPER INTENT for each one.

For each function, determine:
1. purpose - What the developer intended this function to do
2. inputs - Description of expected inputs
3. outputs - Description of expected outputs
4. edge_cases - List of edge cases to consider
5. side_effects - List of side effects (file I/O, DB writes, network calls, etc.)
6. failure_conditions - Conditions under which this function might fail
7. test_focus - Key areas to focus on when testing

FUNCTIONS:
{functions_block}

Respond with a JSON array. Each element must be an object with these exact keys:
  "function_id", "purpose", "inputs", "outputs", "edge_cases" (array of strings),
  "side_effects" (array of strings), "failure_conditions" (array of strings),
  "test_focus" (array of strings).

Return ONLY the JSON array, no markdown fences, no explanation."""


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------

def _parse_intent_response(
    response: str, functions: List[FunctionMetadata], model: str
) -> Dict[str, FunctionIntent]:
    """
    Parse the LLM response into FunctionIntent objects.
    Falls back to creating minimal intents if parsing fails.
    """
    intents: Dict[str, FunctionIntent] = {}

    # Try to extract JSON from response
    text = response.strip()
    # Remove markdown fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(
            l for l in lines if not l.strip().startswith("```")
        )

    try:
        items = json.loads(text)
        if not isinstance(items, list):
            items = [items]
    except json.JSONDecodeError:
        # Try to find JSON array in the response
        start = text.find("[")
        end = text.rfind("]")
        if start >= 0 and end > start:
            try:
                items = json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                items = []
        else:
            items = []

    # Map parsed items to FunctionIntent objects
    fn_id_set = {fn.function_id for fn in functions}
    for item in items:
        if not isinstance(item, dict):
            continue
        fid = item.get("function_id", "")
        if fid not in fn_id_set:
            continue

        intent = FunctionIntent(
            function_id=fid,
            purpose=item.get("purpose", ""),
            inputs=item.get("inputs", ""),
            outputs=item.get("outputs", ""),
            edge_cases=item.get("edge_cases", []) if isinstance(item.get("edge_cases"), list) else [],
            side_effects=item.get("side_effects", []) if isinstance(item.get("side_effects"), list) else [],
            failure_conditions=item.get("failure_conditions", []) if isinstance(item.get("failure_conditions"), list) else [],
            test_focus=item.get("test_focus", []) if isinstance(item.get("test_focus"), list) else [],
            model_used=model,
        )
        intents[fid] = intent

    # Create fallback intents for any functions the LLM missed
    for fn in functions:
        if fn.function_id not in intents:
            intents[fn.function_id] = FunctionIntent(
                function_id=fn.function_id,
                purpose=f"Function '{fn.name}' - intent could not be determined by AI",
                inputs=", ".join(p.name for p in fn.parameters) if fn.parameters else "none",
                outputs=fn.return_type or "unknown",
                edge_cases=[],
                side_effects=[],
                failure_conditions=[],
                test_focus=[],
                model_used=model,
            )

    return intents


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_intent_generation(job_id: str) -> None:
    """
    Phase 3 entry point. Generates semantic intent for all functions.

    Loads the function registry from metadata_registry/functions.json,
    batches functions by file, sends 1 LLM call per file, and saves
    results to intent_registry/intents.json.

    Transitions: INTENT_GENERATED -> BEHAVIOR_ANALYZED
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 3 status
    job.status = JobStatus.INTENT_GENERATED
    job.current_stage = "intent_generated"
    update_job(job)
    _log(job_id, "[INTENT] Phase 3 - Intent Generation started...")

    try:
        # Load function registry
        meta_dir = get_metadata_registry_path(job_id)
        functions_file = meta_dir / "functions.json"
        if not functions_file.exists():
            raise FileNotFoundError(
                "Function registry not found at metadata_registry/functions.json. "
                "Run Phase 2 (Code Analysis) first."
            )

        raw = json.loads(functions_file.read_text(encoding="utf-8"))
        registry = FunctionRegistry(**raw)

        if not registry.functions:
            _log(job_id, "[INTENT] No functions found in registry. Skipping intent generation.")
            all_intents: Dict[str, FunctionIntent] = {}
        else:
            # Group functions by file for batch processing
            by_file: Dict[str, List[FunctionMetadata]] = defaultdict(list)
            for fn in registry.functions:
                by_file[fn.file_path].append(fn)

            _log(job_id, (
                f"[INTENT] Generating intent for {len(registry.functions)} functions "
                f"across {len(by_file)} files (1 LLM call per file)"
            ))

            all_intents = {}
            processed_files = 0

            for file_path, functions in by_file.items():
                processed_files += 1
                _log(job_id, (
                    f"[INTENT] [{processed_files}/{len(by_file)}] "
                    f"Processing {file_path} ({len(functions)} functions)..."
                ))

                prompt = _build_intent_prompt(functions)
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "You are a precise code analysis AI. "
                            "You analyze function signatures and code to determine developer intent. "
                            "Always respond with valid JSON only."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ]

                try:
                    response_text, tokens_used = await groq_chat(
                        messages=messages,
                        job_id=job_id,
                        log_fn=_log,
                        max_tokens=MAX_OUTPUT_TOKENS,
                        temperature=0.2,
                        model=MODEL_INTENT,
                    )

                    file_intents = _parse_intent_response(
                        response_text, functions, MODEL_INTENT
                    )
                    all_intents.update(file_intents)

                    _log(job_id, (
                        f"[INTENT] [{processed_files}/{len(by_file)}] "
                        f"Got {len(file_intents)} intents from {file_path} "
                        f"({tokens_used} tokens)"
                    ))

                except Exception as e:
                    _log(job_id, (
                        f"[INTENT] WARNING: LLM call failed for {file_path}: {e}. "
                        f"Using fallback intents."
                    ))
                    # Create fallback intents for this file
                    for fn in functions:
                        all_intents[fn.function_id] = FunctionIntent(
                            function_id=fn.function_id,
                            purpose=f"Function '{fn.name}' - LLM call failed, intent unknown",
                            inputs=", ".join(p.name for p in fn.parameters) or "none",
                            outputs=fn.return_type or "unknown",
                            model_used="fallback",
                        )

        # Save intent registry
        intent_registry = IntentRegistry(
            job_id=job_id,
            intents=all_intents,
        )
        save_intent_registry(job_id, intent_registry)

        # Update job
        job = get_job(job_id)
        if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
            return

        job.intent_registry = intent_registry.model_dump()
        job.metrics.intent_count = len(all_intents)
        update_job(job)

        _log(job_id, (
            f"[INTENT] Phase 3 complete. "
            f"Generated {len(all_intents)} intents. "
            f"Saved to intent_registry/intents.json"
        ))

        # Chain to Phase 4 (Behavior Extraction)
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            _log(job_id, "[INTENT] Handoff -> Phase 4 (Behavior Extraction)")
            from behavior_engine.behavior_extractor import run_behavior_extraction
            await run_behavior_extraction(job_id)

    except Exception as exc:
        _fail(job_id, f"Intent generation failed: {exc}")
