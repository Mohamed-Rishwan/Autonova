"""
Phase 5 - Intent vs Behavior Comparison

Compares intent (from Phase 3) against actual behavior (from Phase 4)
to detect logical mismatches using rule-based analysis (no AI).

Checks performed:
  - Missing error handling (intent says handle errors, behavior has no try/except)
  - Missing return values (intent describes outputs, behavior returns nothing)
  - Missing validation (intent mentions edge cases, behavior has no guards)
  - Operator mismatches (intent says add, behavior uses subtraction)
  - Missing side effects handling
  - Unused parameters

Output per function:
  function_id, comparison_status, mismatch_type, severity, explanation, suggested_fix

Saves to mismatch_registry/mismatches.json.

On success, sets status to TEST_GENERATED and chains to Phase 6
(test_engine.test_generator.run_test_generation).
"""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from models.job import get_job, update_job, JobStatus
from models.function import (
    FunctionIntent, FunctionBehavior, IntentRegistry, BehaviorRegistry,
    BehaviorComparison, MismatchReport,
)
from services.workspace import (
    get_intent_registry_path,
    get_behavior_registry_path,
    get_mismatch_registry_path,
    get_reports_path,
    append_log,
)
from comparison_engine.mismatch_registry import save_mismatch_report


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
# Comparison rules
# ---------------------------------------------------------------------------

def _check_missing_error_handling(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> Optional[BehaviorComparison]:
    """
    If intent mentions failure conditions but behavior has no
    try/except or error checking, flag as mismatch.
    """
    has_error_handling = (
        "try/except" in behavior.control_flow
        or "try" in behavior.control_flow
        or "catch" in behavior.control_flow
        or len(behavior.raises) > 0
    )

    if intent.failure_conditions and not has_error_handling:
        return BehaviorComparison(
            function_id=intent.function_id,
            comparison_status="mismatch",
            has_mismatch=True,
            mismatch_type="missing_error_handling",
            severity="high",
            explanation=(
                f"Intent specifies {len(intent.failure_conditions)} failure conditions "
                f"({', '.join(intent.failure_conditions[:3])}), but the implementation "
                f"has no error handling (no try/except, no raises)."
            ),
            suggested_fix=(
                "Add try/except blocks or validation checks to handle the "
                "documented failure conditions."
            ),
        )
    return None


def _check_missing_return(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> Optional[BehaviorComparison]:
    """
    If intent describes outputs but behavior has no return statements,
    flag as mismatch.
    """
    outputs_lower = intent.outputs.lower() if intent.outputs else ""
    has_meaningful_output = (
        outputs_lower
        and outputs_lower not in ("none", "void", "nothing", "n/a", "unknown", "")
    )
    has_return = len(behavior.return_statements) > 0

    if has_meaningful_output and not has_return:
        return BehaviorComparison(
            function_id=intent.function_id,
            comparison_status="mismatch",
            has_mismatch=True,
            mismatch_type="missing_return",
            severity="high",
            explanation=(
                f"Intent says function should output '{intent.outputs}', "
                f"but no return statements were found in the implementation."
            ),
            suggested_fix=(
                "Add appropriate return statement(s) matching the documented output."
            ),
        )
    return None


def _check_missing_validation(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> Optional[BehaviorComparison]:
    """
    If intent lists edge cases but behavior has no conditional guards
    (no if/assert), flag as potential mismatch.
    """
    has_guards = (
        "if" in behavior.control_flow
        or "assert" in behavior.control_flow
    )

    if intent.edge_cases and len(intent.edge_cases) >= 2 and not has_guards:
        return BehaviorComparison(
            function_id=intent.function_id,
            comparison_status="mismatch",
            has_mismatch=True,
            mismatch_type="missing_validation",
            severity="medium",
            explanation=(
                f"Intent lists {len(intent.edge_cases)} edge cases "
                f"({', '.join(intent.edge_cases[:3])}), but the implementation "
                f"has no conditional checks (no if/assert)."
            ),
            suggested_fix=(
                "Add input validation or guard clauses to handle the "
                "documented edge cases."
            ),
        )
    return None


def _check_operator_mismatch(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> Optional[BehaviorComparison]:
    """
    Check for operator mismatches. For example, if intent says 'add' or 'sum'
    but behavior uses subtraction operator.
    """
    purpose_lower = intent.purpose.lower() if intent.purpose else ""

    # Map intent keywords to expected/unexpected operators
    checks = [
        (["add", "sum", "plus", "addition", "increment"], "+", "-",
         "addition", "subtraction"),
        (["subtract", "minus", "difference", "decrement"], "-", "+",
         "subtraction", "addition"),
        (["multiply", "product", "times"], "*", "/",
         "multiplication", "division"),
        (["divide", "division", "quotient"], "/", "*",
         "division", "multiplication"),
    ]

    for keywords, expected_op, wrong_op, expected_word, wrong_word in checks:
        if any(kw in purpose_lower for kw in keywords):
            has_expected = expected_op in behavior.operators
            has_wrong = wrong_op in behavior.operators
            if has_wrong and not has_expected:
                return BehaviorComparison(
                    function_id=intent.function_id,
                    comparison_status="mismatch",
                    has_mismatch=True,
                    mismatch_type="operator_mismatch",
                    severity="critical",
                    explanation=(
                        f"Intent suggests {expected_word}, but implementation "
                        f"uses {wrong_word} operator ('{wrong_op}' instead of '{expected_op}')."
                    ),
                    suggested_fix=(
                        f"Replace '{wrong_op}' operator with '{expected_op}' "
                        f"to match the intended {expected_word} operation."
                    ),
                )

    return None


def _check_missing_side_effects(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> Optional[BehaviorComparison]:
    """
    If intent mentions side effects but behavior does not appear to
    have matching calls, flag as potential mismatch.
    """
    if not intent.side_effects:
        return None

    # Check if behavior has any function calls at all
    if not behavior.dependency_calls:
        return BehaviorComparison(
            function_id=intent.function_id,
            comparison_status="warning",
            has_mismatch=True,
            mismatch_type="missing_side_effects",
            severity="low",
            explanation=(
                f"Intent mentions side effects ({', '.join(intent.side_effects[:3])}), "
                f"but no dependency calls were detected in the implementation."
            ),
            suggested_fix=(
                "Verify that the function performs the documented side effects "
                "(file I/O, DB operations, network calls, etc.)."
            ),
        )
    return None


# ---------------------------------------------------------------------------
# Compare a single function
# ---------------------------------------------------------------------------

def _compare_function(
    intent: FunctionIntent, behavior: FunctionBehavior
) -> BehaviorComparison:
    """
    Run all comparison rules on a single function.
    Returns the highest-severity mismatch found, or a 'match' result.
    """
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    mismatches: List[BehaviorComparison] = []

    # Run all checks
    checks = [
        _check_operator_mismatch(intent, behavior),
        _check_missing_error_handling(intent, behavior),
        _check_missing_return(intent, behavior),
        _check_missing_validation(intent, behavior),
        _check_missing_side_effects(intent, behavior),
    ]

    for result in checks:
        if result is not None:
            mismatches.append(result)

    if not mismatches:
        return BehaviorComparison(
            function_id=intent.function_id,
            comparison_status="match",
            has_mismatch=False,
            mismatch_type="",
            severity="low",
            explanation="Intent and behavior appear consistent.",
            suggested_fix="",
        )

    # Return the highest-severity mismatch
    mismatches.sort(key=lambda m: severity_order.get(m.severity, 99))
    return mismatches[0]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_comparison(job_id: str) -> None:
    """
    Phase 5 entry point. Compares intent vs behavior for all functions.

    Loads intent_registry/intents.json and behavior_registry/behaviors.json,
    runs rule-based comparison checks, and saves results to
    mismatch_registry/mismatches.json.

    Transitions: LOGIC_ANALYZED -> TEST_GENERATED
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 5 status
    job.status = JobStatus.LOGIC_ANALYZED
    job.current_stage = "logic_analyzed"
    update_job(job)
    _log(job_id, "[COMPARE] Phase 5 - Intent vs Behavior Comparison started...")

    try:
        # Load intent registry
        intent_file = get_intent_registry_path(job_id) / "intents.json"
        if not intent_file.exists():
            raise FileNotFoundError(
                "Intent registry not found. Run Phase 3 first."
            )
        intent_data = json.loads(intent_file.read_text(encoding="utf-8"))
        intent_registry = IntentRegistry(**intent_data)

        # Load behavior registry
        behavior_file = get_behavior_registry_path(job_id) / "behaviors.json"
        if not behavior_file.exists():
            raise FileNotFoundError(
                "Behavior registry not found. Run Phase 4 first."
            )
        behavior_data = json.loads(behavior_file.read_text(encoding="utf-8"))
        behavior_registry = BehaviorRegistry(**behavior_data)

        # Find common function IDs
        common_ids = set(intent_registry.intents.keys()) & set(
            behavior_registry.behaviors.keys()
        )
        _log(job_id, (
            f"[COMPARE] Comparing {len(common_ids)} functions "
            f"(intents: {len(intent_registry.intents)}, "
            f"behaviors: {len(behavior_registry.behaviors)})"
        ))

        # Run comparisons
        comparisons: List[BehaviorComparison] = []
        mismatch_count = 0
        critical_count = 0
        high_count = 0

        for fid in sorted(common_ids):
            intent = intent_registry.intents[fid]
            behavior = behavior_registry.behaviors[fid]

            comparison = await asyncio.to_thread(
                _compare_function, intent, behavior
            )
            comparisons.append(comparison)

            if comparison.has_mismatch:
                mismatch_count += 1
                if comparison.severity == "critical":
                    critical_count += 1
                elif comparison.severity == "high":
                    high_count += 1

        # Also add entries for functions with intent but no behavior (or vice versa)
        intent_only = set(intent_registry.intents.keys()) - set(
            behavior_registry.behaviors.keys()
        )
        for fid in sorted(intent_only):
            comparisons.append(BehaviorComparison(
                function_id=fid,
                comparison_status="incomplete",
                has_mismatch=False,
                mismatch_type="missing_behavior",
                severity="low",
                explanation="Intent exists but no behavior was extracted.",
                suggested_fix="",
            ))

        behavior_only = set(behavior_registry.behaviors.keys()) - set(
            intent_registry.intents.keys()
        )
        for fid in sorted(behavior_only):
            comparisons.append(BehaviorComparison(
                function_id=fid,
                comparison_status="incomplete",
                has_mismatch=False,
                mismatch_type="missing_intent",
                severity="low",
                explanation="Behavior exists but no intent was generated.",
                suggested_fix="",
            ))

        # Build and save mismatch report
        report = MismatchReport(
            job_id=job_id,
            comparisons=comparisons,
            mismatch_count=mismatch_count,
            critical_count=critical_count,
            high_count=high_count,
        )
        save_mismatch_report(job_id, report)

        # Also save a copy in reports/ for the reporting engine
        reports_dir = get_reports_path(job_id)
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_file = reports_dir / "mismatch_report.json"
        report_file.write_text(
            json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Update job
        job = get_job(job_id)
        if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
            return

        job.mismatch_report = report.model_dump()
        job.metrics.mismatch_count = mismatch_count
        update_job(job)

        _log(job_id, (
            f"[COMPARE] Phase 5 complete. "
            f"Compared {len(common_ids)} functions. "
            f"Mismatches: {mismatch_count} "
            f"(critical: {critical_count}, high: {high_count}). "
            f"Saved to mismatch_registry/mismatches.json"
        ))

        # Chain to Phase 6 (Test Generation)
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            _log(job_id, "[COMPARE] Handoff -> Phase 6 (Test Generation)")
            from test_engine.test_generator import run_test_generation
            await run_test_generation(job_id)

    except Exception as exc:
        _fail(job_id, f"Comparison failed: {exc}")
