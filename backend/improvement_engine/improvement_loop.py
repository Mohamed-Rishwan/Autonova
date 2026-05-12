"""
Phase 8 - Autonomous Improvement Loop (improvement_engine/improvement_loop.py)

Iteratively improves code until quality thresholds are met:
  1. Run tests in Docker
  2. Analyze failing tests (identify faulty functions)
  3. Call Groq (MODEL_REFACTOR) to generate fix suggestions
  4. Apply code changes
  5. Regenerate tests if needed
  6. Rerun tests

Loop exit conditions:
  - coverage >= 95% AND failure_rate <= 5%
  - MAX_ITER (10) reached
  - 3 consecutive no-change streak

Saves each iteration to improvement_iterations/.
On exit: sets status to SECURITY_ANALYSIS, chains to
analyzer.security_scanner.run_security_analysis.
"""

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from models.job import get_job, update_job, JobStatus, LanguageTools
from services.workspace import (
    get_extracted_path,
    get_workspace_path,
    get_iterations_path,
    get_metadata_registry_path,
    append_log,
)
from test_engine.docker_executor import (
    _docker_available,
    _resolve_image,
    _run_docker,
    _run_local,
    _build_command,
    _parse_output,
)

from improvement_engine.bug_locator import locate_failing_functions
from improvement_engine.code_refactor_agent import (
    generate_code_fixes,
    apply_changes,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_ITER = 20
COVERAGE_TARGET = 95.0
FAILURE_RATE_TARGET = 5.0

# Improvement metric weights
W_COVERAGE = 0.40
W_PASS_RATE = 0.35
W_FAIL_RATE = 0.25


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _advance(job_id: str, msg: str) -> None:
    _log(job_id, msg)


# ---------------------------------------------------------------------------
# Iteration snapshot
# ---------------------------------------------------------------------------

def _save_iteration(job_id: str, n: int, data: dict) -> None:
    itr_dir = get_iterations_path(job_id)
    itr_dir.mkdir(parents=True, exist_ok=True)
    path = itr_dir / f"iteration_{n}.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Best-state snapshot / rollback helpers
# ---------------------------------------------------------------------------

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


def _snapshot_workspace(workspace: Path, langs: List[str]) -> Dict[str, str]:
    """Capture all source+test file contents into an in-memory dict."""
    exts: set = set()
    for lang in langs:
        exts |= LANG_EXTS.get(lang, {".py"})
    snapshot: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(str(workspace), onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            p = Path(dirpath) / fname
            if p.suffix not in exts:
                continue
            try:
                rel = str(p.relative_to(workspace)).replace("\\", "/")
                snapshot[rel] = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass
    return snapshot


def _restore_snapshot(workspace: Path, snapshot: Dict[str, str]) -> None:
    """Restore workspace files from a snapshot."""
    for rel, content in snapshot.items():
        dest = workspace / rel
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        except Exception:
            pass


def _quality_score(coverage: float, pass_rate: float, failure_rate: float) -> float:
    """Composite quality metric for comparing states."""
    # A state where every test fails is not better just because coverage is high.
    # Branch/line coverage with 0% pass rate is a red herring — collapse it to near zero
    # so the rollback logic doesn't treat "100% JS coverage, all tests failing" as the
    # best state and undo every real improvement made to Python/C/Java.
    if failure_rate >= 99.0 and pass_rate <= 1.0:
        return coverage * 0.05
    return coverage * 0.5 + pass_rate * 0.35 + (100.0 - failure_rate) * 0.15


# ---------------------------------------------------------------------------
# Test runner (reuses executor internals)
# ---------------------------------------------------------------------------

async def _run_tests(
    job_id: str,
    lt: LanguageTools,
    image: str,
    workspace: Path,
    use_docker: bool = True,
) -> Tuple[int, int, float, bool, str]:
    """
    Run the full test suite in Docker or locally.
    Returns (passed, failed, coverage, build_ok, raw_output).
    """
    command = _build_command(lt, workspace=workspace)
    if use_docker:
        returncode, output = await _run_docker(image, workspace, command, job_id)
    else:
        returncode, output = await _run_local(workspace, command, job_id)
    passed, failed, coverage, build_ok = _parse_output(lt.language, output, workspace)
    return passed, failed, coverage, build_ok, output


# ---------------------------------------------------------------------------
# Function registry loader
# ---------------------------------------------------------------------------

def _load_fn_registry(job_id: str) -> List[dict]:
    """Load function registry entries for targeted improvement context."""
    try:
        path = get_metadata_registry_path(job_id) / "functions.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data.get("functions", [])
    except Exception:
        pass
    return []


# ---------------------------------------------------------------------------
# Improvement percentage
# ---------------------------------------------------------------------------

def _calc_improvement_pct(
    baseline_cov: float,
    baseline_pass: float,
    baseline_fail: float,
    current_cov: float,
    current_pass: float,
    current_fail: float,
) -> float:
    """Weighted improvement score."""
    cov_gain = max(0.0, current_cov - baseline_cov)
    pass_gain = max(0.0, current_pass - baseline_pass)
    fail_red = max(0.0, baseline_fail - current_fail)

    cov_room = max(1.0, 100.0 - baseline_cov)
    pass_room = max(1.0, 100.0 - baseline_pass)
    fail_room = max(1.0, baseline_fail)

    score = (
        W_COVERAGE * (cov_gain / cov_room) * 100 +
        W_PASS_RATE * (pass_gain / pass_room) * 100 +
        W_FAIL_RATE * (fail_red / fail_room) * 100
    )
    return round(score, 2)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def run_improvement_loop(job_id: str) -> None:
    """
    Phase 8 entry point. Called after test execution.
    Runs the improvement loop until thresholds are met or MAX_ITER reached.
    Fixes ALL detected languages, not just the primary one.
    On exit: sets status to SECURITY_ANALYSIS, chains to
    analyzer.security_scanner.run_security_analysis.
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 8 status
    job.status = JobStatus.IMPROVING
    job.current_stage = "improving"
    update_job(job)
    _log(job_id, f"[IMPROVE] Improvement loop started (max {MAX_ITER} iterations).")
    _log(job_id, f"[IMPROVE] Targets: coverage >= {COVERAGE_TARGET}%, failure rate <= {FAILURE_RATE_TARGET}%")

    # ---- Preserve baseline metrics ----
    baseline_cov = job.metrics.coverage
    baseline_pass = job.metrics.pass_rate
    baseline_fail = job.metrics.failure_rate

    # ---- Check Docker availability ----
    use_docker = await _docker_available()
    if not use_docker:
        _log(job_id, "[IMPROVE] Docker not available. Using local execution.")

    from test_engine.test_runner import TOOL_DEFAULTS, _setup_java_project, _setup_js_project, _setup_c_project
    workspace = get_extracted_path(job_id)

    # ---- Build tool list for ALL detected languages ----
    all_languages = job.languages if job.languages else ["Python"]
    _log(job_id, f"[IMPROVE] Languages to improve: {all_languages}")

    # List of (lang, LanguageTools, docker_image_str)
    lang_tool_image: List[Tuple[str, LanguageTools, str]] = []

    for run_lang in all_languages:
        defaults = TOOL_DEFAULTS.get(run_lang, TOOL_DEFAULTS["Python"])
        run_lt = LanguageTools(
            language=run_lang,
            test_framework=defaults["test_framework"],
            coverage_tool=defaults["coverage_tool"],
            build_tool=defaults["build_tool"],
            test_command=defaults["test_command"],
            coverage_command=defaults["coverage_command"],
            build_command=defaults["build_command"],
        )
        run_image = (
            await _resolve_image(defaults["docker_image"], run_lang, job_id)
            if use_docker else ""
        )
        lang_tool_image.append((run_lang, run_lt, run_image))

        # Per-language workspace setup
        if run_lang == "Python":
            from test_engine.test_runner import _setup_python_project
            _setup_python_project(workspace, job_id)
        elif run_lang == "Java":
            _setup_java_project(workspace, job_id)
        elif run_lang in ("JavaScript", "TypeScript"):
            _setup_js_project(workspace, job_id, lang=run_lang)
        elif run_lang == "C":
            _setup_c_project(workspace, job_id)

    # The refactor agent uses groq_chat(), so gate on GROQ_API_KEY + package availability
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    _groq_pkg_ok = True
    try:
        import groq as _g  # noqa: F401
    except ImportError:
        _groq_pkg_ok = False

    llm_avail = bool(groq_key and groq_key != "your-key-here" and _groq_pkg_ok)

    if not _groq_pkg_ok:
        _log(job_id, "[IMPROVE] WARNING: 'groq' package not installed. Run: pip install groq>=1.0.0 -- AI improvements disabled.")
    elif not llm_avail:
        _log(job_id, "[IMPROVE] GROQ_API_KEY not set -- will run tests but skip AI improvements.")

    # ---- Load function registry for targeted fix context ----
    functions = _load_fn_registry(job_id)

    # ---- Best-state tracking for rollback ----
    best_score: float = _quality_score(
        job.metrics.coverage, job.metrics.pass_rate, job.metrics.failure_rate
    )
    best_snapshot: Optional[Dict[str, str]] = _snapshot_workspace(workspace, all_languages)
    best_coverage: float = job.metrics.coverage
    best_pass_rate: float = job.metrics.pass_rate
    best_failure_rate: float = job.metrics.failure_rate

    # ---- Improvement loop ----
    no_progress_streak = 0
    zero_tests_streak = 0
    stagnation_streak = 0
    prev_passed = -1
    prev_failed = -1
    iteration = 0
    regression_warning = False

    while True:
        iteration += 1
        _log(job_id, (
            f"[IMPROVE] --- Iteration {iteration} "
            f"(target: cov>={COVERAGE_TARGET}%, fail<={FAILURE_RATE_TARGET}%) ---"
        ))

        # ---- Run tests for every language; store per-language output ----
        total_passed = 0
        total_failed = 0
        all_coverage = []
        all_build_ok = True
        lang_outputs: List[Tuple[str, int, int, float, str]] = []  # (lang, p, f, cov, out)

        for run_lang, run_lt, run_image in lang_tool_image:
            lp, lf, lcov, lbuild, lout = await _run_tests(
                job_id, run_lt, run_image, workspace, use_docker=use_docker
            )
            total_passed += lp
            total_failed += lf
            if lcov > 0:
                all_coverage.append(lcov)
            all_build_ok = all_build_ok and lbuild
            lang_outputs.append((run_lang, lp, lf, lcov, lout))
            _log(job_id, (
                f"[IMPROVE] [{run_lang}] passed={lp}, failed={lf}, cov={lcov:.1f}%"
            ))

        passed = total_passed
        failed = total_failed
        coverage = round(sum(all_coverage) / len(all_coverage) if all_coverage else 0.0, 2)
        build_ok = all_build_ok

        total = passed + failed
        pass_rate = round((passed / total * 100) if total > 0 else 0.0, 2)
        failure_rate = round((failed / total * 100) if total > 0 else 0.0, 2)

        _log(job_id, (
            f"[IMPROVE] i{iteration}: passed={passed}, failed={failed}, "
            f"cov={coverage:.1f}%, pass_rate={pass_rate:.1f}%, fail={failure_rate:.1f}%"
        ))

        # ---- Stagnation detection: same results as previous iteration ----
        if passed == prev_passed and failed == prev_failed:
            stagnation_streak += 1
            _log(job_id, (
                f"[IMPROVE] Results unchanged from previous iteration "
                f"(stagnation={stagnation_streak}/2)"
            ))
            if stagnation_streak >= 2:
                _log(job_id, (
                    "[IMPROVE] Stagnation: results identical for 2 consecutive "
                    "iterations despite code changes. Stopping to save API tokens."
                ))
                break
        else:
            stagnation_streak = 0
        prev_passed = passed
        prev_failed = failed

        # Update job metrics
        job = get_job(job_id)
        if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
            return

        job.metrics.total_tests = total
        job.metrics.passed_tests = passed
        job.metrics.failed_tests = failed
        job.metrics.pass_rate = pass_rate
        job.metrics.failure_rate = failure_rate
        job.metrics.coverage = coverage
        job.metrics.build_success = build_ok
        job.metrics.iteration = iteration
        job.metrics.improvement_pct = _calc_improvement_pct(
            baseline_cov, baseline_pass, baseline_fail,
            coverage, pass_rate, failure_rate,
        )
        update_job(job)

        # Save iteration snapshot
        _save_iteration(job_id, iteration, {
            "iteration": iteration,
            "passed": passed,
            "failed": failed,
            "total": total,
            "coverage": coverage,
            "pass_rate": pass_rate,
            "failure_rate": failure_rate,
            "build_ok": build_ok,
            "improvement_pct": job.metrics.improvement_pct,
        })

        # ---- Early exit: no tests running at all ----
        if total == 0:
            zero_tests_streak += 1
            _log(job_id, (
                f"[IMPROVE] No tests found/executed (streak={zero_tests_streak}/2)."
            ))
            if zero_tests_streak >= 2:
                _log(job_id, "[IMPROVE] 2 consecutive zero-test iterations. Stopping.")
                break
        else:
            zero_tests_streak = 0

        # ---- Primary exit: thresholds met ----
        if coverage >= COVERAGE_TARGET and failure_rate <= FAILURE_RATE_TARGET:
            _log(job_id, (
                f"[IMPROVE] Thresholds met at iteration {iteration}! "
                f"Coverage={coverage}%, FailRate={failure_rate}%"
            ))
            break

        # ---- Safety exits ----
        if iteration >= MAX_ITER:
            _log(job_id, f"[IMPROVE] Safety limit ({MAX_ITER} iterations) reached.")
            break

        if not llm_avail:
            _log(job_id, "[IMPROVE] Cannot improve without Groq API key. Stopping loop.")
            break

        if failed == 0 and total > 0 and coverage >= COVERAGE_TARGET:
            _log(job_id, "[IMPROVE] All tests passing and coverage target met. Done.")
            break

        # ---- Rollback check: if current state is significantly worse than best, restore ----
        current_score = _quality_score(coverage, pass_rate, failure_rate)
        if current_score > best_score:
            # New best state — save snapshot
            best_score = current_score
            best_coverage = coverage
            best_pass_rate = pass_rate
            best_failure_rate = failure_rate
            best_snapshot = _snapshot_workspace(workspace, all_languages)
            regression_warning = False
            _log(job_id, (
                f"[IMPROVE] New best state: cov={coverage:.1f}%, pass={pass_rate:.1f}% (score={best_score:.1f})"
            ))
        elif best_snapshot and (best_score - current_score) > 15.0:
            # Significant regression — restore best state
            _log(job_id, (
                f"[IMPROVE] Regression detected (score {current_score:.1f} vs best {best_score:.1f}). "
                f"Restoring best state: cov={best_coverage:.1f}%, pass={best_pass_rate:.1f}%"
            ))
            _restore_snapshot(workspace, best_snapshot)
            regression_warning = True
            
            # Since files are restored, current metrics are inaccurate for the NEXT loop prompt.
            # Continue immediately so the next iteration re-runs tests on the restored best state
            # and gets an accurate test log (lout) to pass to the AI, ALONG with regression_warning.
            continue
            
        # If current_score == best_score, we do nothing and keep regression_warning intact.

        # ---- Generate improvements for EACH language that has failures ----
        any_changes = False
        for run_lang, lp, lf, lcov, lout in lang_outputs:
            # Skip only if tests actually ran and all passed (lf=0 with lp>0 or cov>0).
            # If lf=0 AND lp=0 AND lcov=0.0 it's a build error — still attempt to fix.
            if lf == 0 and (lp > 0 or lcov > 0.0):
                continue

            _log(job_id, f"[IMPROVE] Fixing {run_lang} (failed={lf}, cov={lcov:.1f}%)...")

            # Find failing functions for this language only
            lang_fns = [fn for fn in functions if fn.get("language") == run_lang]
            failing_fns = locate_failing_functions(lout, lang_fns) if lang_fns else []
            if failing_fns:
                _log(job_id, (
                    f"[IMPROVE] Failing functions identified: "
                    f"{', '.join(fn['name'] for fn in failing_fns)}"
                ))

            changes = await generate_code_fixes(
                job_id=job_id,
                iteration=iteration,
                lang=run_lang,
                failure_output=lout,
                workspace=workspace,
                failing_fns=failing_fns,
                log_fn=_log,
                regression_warning=regression_warning,
            )

            if changes:
                n_applied = apply_changes(workspace, changes)
                _log(job_id, (
                    f"[IMPROVE] [{run_lang}] Applied {n_applied} file change(s): "
                    f"{', '.join(p for p, _ in changes)}"
                ))
                any_changes = True

        if not any_changes:
            no_progress_streak += 1
            _log(job_id, f"[IMPROVE] No changes across all languages (streak={no_progress_streak}/3).")
            if no_progress_streak >= 3:
                _log(job_id, "[IMPROVE] No further improvements available. Stopping.")
                break
        else:
            no_progress_streak = 0
            # Re-run language setup after code changes (new files may need
            # to be moved into Maven directories, conftest updated, etc.)
            for run_lang, _, _ in lang_tool_image:
                try:
                    if run_lang == "Python":
                        from test_engine.test_runner import _setup_python_project
                        _setup_python_project(workspace, job_id)
                    elif run_lang == "Java":
                        _setup_java_project(workspace, job_id)
                    elif run_lang in ("JavaScript", "TypeScript"):
                        _setup_js_project(workspace, job_id, lang=run_lang)
                    elif run_lang == "C":
                        _setup_c_project(workspace, job_id)
                except Exception as setup_exc:
                    _log(job_id, f"[IMPROVE] Setup refresh for {run_lang} failed (non-fatal): {setup_exc}")

    # ---- Final summary & rollback check ----
    job = get_job(job_id)
    if not job:
        return
        
    final_score = _quality_score(job.metrics.coverage, job.metrics.pass_rate, job.metrics.failure_rate)
    if best_snapshot and best_score > final_score:
        _log(job_id, f"[IMPROVE] Loop ended in regressed state (score {final_score:.1f} vs best {best_score:.1f}). Restoring best state mathematically.")
        _restore_snapshot(workspace, best_snapshot)
        job.metrics.coverage = best_coverage
        job.metrics.pass_rate = best_pass_rate
        job.metrics.failure_rate = best_failure_rate
        job.metrics.improvement_pct = _calc_improvement_pct(
            baseline_cov, baseline_pass, baseline_fail,
            best_coverage, best_pass_rate, best_failure_rate,
        )
        update_job(job)

    _log(job_id, (
        f"[IMPROVE] Final state locked: coverage={job.metrics.coverage}%, "
        f"pass_rate={job.metrics.pass_rate}%, "
        f"improvement={job.metrics.improvement_pct}%"
    ))

    # ---- Advance to Phase 9 ----
    _advance(job_id, "[IMPROVE] Handoff -> Phase 9 (Security Analysis)")
    from analyzer.security_scanner import run_security_analysis  # lazy
    await run_security_analysis(job_id)
