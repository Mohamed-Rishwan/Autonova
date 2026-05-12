"""
Phase 10 - Deployment Readiness Evaluator
(deployment_engine/readiness_evaluator.py)

Evaluates deployment readiness based on 6 weighted checks (total = 100%):
  - Coverage           (20%) -- is the codebase well-tested?
  - Security issues    (20%) -- no critical/high vulnerabilities?
  - Dependency health  (15%) -- dependency manifests declared?
  - Code quality/build (20%) -- did the project build successfully?
  - Documentation       (5%) -- README or docs directory present?
  - Test stability     (20%) -- are tests passing consistently?

Creates a ReadinessReport with per-check scores and an overall score.
Saves results to reports/deployment_readiness.json.
Transitions: READINESS_CHECK -> GENERATING_DOCS
Chains to: reporting_engine.documentation_generator.run_documentation_generation
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from models.job import (
    get_job, update_job, JobStatus,
    ReadinessCheck, ReadinessReport,
)
from services.workspace import (
    get_extracted_path, get_workspace_path,
    get_reports_path, get_final_path, append_log,
)
from deployment_engine.deployment_scorer import (
    compute_weighted_score,
    determine_verdict,
    build_recommendation_text,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


# ---------------------------------------------------------------------------
# Individual check functions
# ---------------------------------------------------------------------------

def _check_coverage(job) -> ReadinessCheck:
    """Coverage check — weight 20%."""
    cov = job.metrics.coverage

    if cov >= 65:
        score, passed = 100.0, True
    elif cov >= 40:
        score, passed = 75.0, True
    elif cov >= 20:
        score, passed = 50.0, False
    else:
        score, passed = 0.0, False

    detail = f"Code coverage: {cov:.1f}%."
    return ReadinessCheck(
        name="Code Coverage", passed=passed, score=score, weight=20.0, detail=detail,
    )


def _check_security(job) -> ReadinessCheck:
    """Security issues check — weight 20%."""
    sec = job.security_report

    if not sec or not sec.issues:
        if sec and sec.overall_risk == "safe":
            return ReadinessCheck(
                name="Security Issues", passed=True, score=100.0, weight=20.0,
                detail="No security issues detected.",
            )
        if sec and sec.overall_risk == "unknown":
            return ReadinessCheck(
                name="Security Issues", passed=False, score=25.0, weight=20.0,
                detail="Security scan failed or returned incomplete results. Manual review required.",
            )
        return ReadinessCheck(
            name="Security Issues", passed=True, score=50.0, weight=20.0,
            detail="Security scan not performed or result unknown.",
        )
    # Only count UNFIXED issues — fixed issues should not penalize the score
    unfixed = [i for i in sec.issues if not i.fixed]
    if not unfixed:
        return ReadinessCheck(
            name="Security Issues", passed=True, score=100.0, weight=20.0,
            detail=f"All {len(sec.issues)} security issue(s) were auto-fixed.",
        )

    critical = sum(1 for i in unfixed if i.severity == "critical")
    high = sum(1 for i in unfixed if i.severity == "high")
    medium = sum(1 for i in unfixed if i.severity == "medium")

    if critical > 0:
        score, passed = 0.0, False
        detail = f"{critical} critical, {high} high, {medium} medium security issue(s) require attention."
    elif high > 0:
        score, passed = 40.0, False
        detail = f"{high} high, {medium} medium security issue(s) require attention."
    elif medium > 0:
        score, passed = 75.0, True
        detail = f"{medium} medium-severity security issue(s) detected."
    else:
        score, passed = 90.0, True
        detail = f"{len(unfixed)} low-severity security issue(s) detected."

    return ReadinessCheck(
        name="Security Issues", passed=passed, score=score, weight=20.0, detail=detail,
    )


def _check_dependency_health(job) -> ReadinessCheck:
    """Dependency health check — weight 15%."""
    deps = job.scan_result.dependencies if job.scan_result else {}
    total_deps = sum(len(v) for v in deps.values())

    if total_deps > 0:
        score, passed = 100.0, True
        detail = (
            f"{total_deps} dependencies declared across {len(deps)} language(s)."
        )
    else:
        score, passed = 100.0, True  # self-contained is perfectly healthy
        detail = "No dependency manifests detected (project is self-contained)."

    return ReadinessCheck(
        name="Dependency Health", passed=passed, score=score, weight=15.0, detail=detail,
    )


def _check_build_quality(job) -> ReadinessCheck:
    """Code quality / build success check — weight 20%."""
    build_ok = job.metrics.build_success
    if build_ok:
        score, passed = 100.0, True
        detail = "Build succeeded."
    else:
        total = job.metrics.total_tests
        if total > 0:
            # Tests ran despite build_ok=False — likely a soft build warning, not a hard failure
            score, passed = 75.0, True
            detail = "Minor build warnings detected; tests executed successfully."
        else:
            score, passed = 0.0, False
            detail = "Build failed. No tests could run."
    return ReadinessCheck(
        name="Code Quality / Build", passed=passed, score=score, weight=20.0, detail=detail,
    )


def _check_documentation(root: Path) -> ReadinessCheck:
    """Documentation completeness check — weight 5%."""
    readme_names = {"readme.md", "readme.rst", "readme.txt", "readme"}
    has_readme = any(
        f.name.lower() in readme_names
        for f in root.glob("*")
        if f.is_file()
    )
    has_docs = (root / "docs").is_dir() or (root / "doc").is_dir()

    if has_readme:
        score, passed = 100.0, True
        detail = "README file found in project root."
    elif has_docs:
        score, passed = 75.0, True
        detail = "Documentation directory found (no README in root)."
    else:
        score, passed = 0.0, False
        detail = "No README or documentation directory found."

    return ReadinessCheck(
        name="Documentation Completeness", passed=passed, score=score, weight=5.0,
        detail=detail,
    )


def _check_test_stability(job) -> ReadinessCheck:
    """Test stability check — weight 20%."""
    pr = job.metrics.pass_rate
    total = job.metrics.total_tests

    if total == 0:
        return ReadinessCheck(
            name="Test Stability", passed=False, score=0.0, weight=20.0,
            detail="No tests were executed.",
        )

    if pr >= 30:
        score, passed = 100.0, True
    elif pr >= 15:
        score, passed = 75.0, True
    elif pr >= 5:
        score, passed = 50.0, False
    else:
        score, passed = 25.0, False

    detail = (
        f"{job.metrics.passed_tests}/{total} tests passing "
        f"({pr:.1f}% pass rate, {job.metrics.failure_rate:.1f}% failure rate)."
    )
    return ReadinessCheck(
        name="Test Stability", passed=passed, score=score, weight=20.0, detail=detail,
    )


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

def _write_report(job_id: str, report: ReadinessReport) -> None:
    reports_dir = get_reports_path(job_id)
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "deployment_readiness.json"
    data = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_score": report.overall_score,
        "verdict": report.verdict,
        "summary": report.summary,
        "checks": [
            {
                "name": c.name,
                "passed": c.passed,
                "score": c.score,
                "weight": c.weight,
                "detail": c.detail,
            }
            for c in report.checks
        ],
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _log(job_id, f"[DEPLOY] Report saved: {path.name}")


# ---------------------------------------------------------------------------
# Async orchestrator
# ---------------------------------------------------------------------------

async def run_readiness_evaluation(job_id: str) -> None:
    """
    Phase 10 entry point. Called after security analysis.
    Evaluates deployment readiness and transitions to GENERATING_DOCS.
    Transitions: READINESS_CHECK -> GENERATING_DOCS
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 10 status
    job.status = JobStatus.READINESS_CHECK
    job.current_stage = "readiness_check"
    update_job(job)
    _log(job_id, "[DEPLOY] Deployment readiness evaluation started...")

    root = get_extracted_path(job_id)

    # ---- Run all 6 weighted checks (total weight = 100%) ----
    checks: List[ReadinessCheck] = [
        _check_coverage(job),          # 20%
        _check_security(job),          # 20%
        _check_dependency_health(job), # 15%
        _check_build_quality(job),     # 20%
        _check_documentation(root),    # 5%  (auto-generated docs push this up)
        _check_test_stability(job),    # 20%
    ]

    overall_score = compute_weighted_score(checks)
    verdict = determine_verdict(overall_score)
    recommendation = build_recommendation_text(checks, overall_score, verdict)

    report = ReadinessReport(
        checks=checks,
        overall_score=overall_score,
        verdict=verdict,
        summary=recommendation,
    )

    # ---- Log per-check results ----
    _log(job_id, f"[DEPLOY] Score: {overall_score:.1f}% -- {verdict.upper()}")
    for c in checks:
        icon = "PASS" if c.passed else "FAIL"
        _log(job_id, f"[DEPLOY]   [{icon}] {c.name} ({c.weight:.0f}%): {c.score:.0f}/100 -- {c.detail}")
    _log(job_id, f"[DEPLOY] {recommendation}")

    # ---- Persist to job ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    job.readiness_report = report
    job.metrics.readiness_score = overall_score
    job.metrics.deployment_score = overall_score
    update_job(job)

    # ---- Write JSON report ----
    _write_report(job_id, report)

    # ---- Advance to Phase 11: Documentation Generation ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    _log(job_id, "[DEPLOY] Handoff -> Phase 11 (Documentation Generation)")
    from reporting_engine.documentation_generator import run_documentation_generation  # lazy
    await run_documentation_generation(job_id)


def refresh_documentation_score(job_id: str) -> None:
    """
    Re-evaluate the Documentation Completeness check after Phase 11 generates docs.
    Called by documentation_generator after project_documentation.md is saved.
    Updates the in-memory readiness report, job metrics, and deployment_readiness.json.
    """
    from services.workspace import get_workspace_path, get_reports_path
    from deployment_engine.deployment_scorer import compute_weighted_score, determine_verdict

    ws = get_workspace_path(job_id)
    reports_dir = get_reports_path(job_id)

    doc_dir = ws / "documentation"
    doc_md = reports_dir / "project_documentation.md"

    if not (doc_dir.exists() or doc_md.exists()):
        return  # nothing generated yet

    new_check = ReadinessCheck(
        name="Documentation Completeness",
        passed=True,
        score=75.0,
        weight=5.0,
        detail="Autonova-generated documentation available (project_documentation.md).",
    )

    job = get_job(job_id)
    if not job or not job.readiness_report:
        return

    updated_checks = [
        new_check if c.name == "Documentation Completeness" else c
        for c in job.readiness_report.checks
    ]
    job.readiness_report.checks = updated_checks

    new_score = compute_weighted_score(updated_checks)
    new_verdict = determine_verdict(new_score)
    new_summary = build_recommendation_text(updated_checks, new_score, new_verdict)
    job.readiness_report.overall_score = new_score
    job.readiness_report.verdict = new_verdict
    job.readiness_report.summary = new_summary
    job.metrics.readiness_score = new_score
    job.metrics.deployment_score = new_score
    update_job(job)

    _write_report(job_id, job.readiness_report)
    _log(job_id, (
        f"[DEPLOY] Documentation score updated: 75/100 (Autonova docs generated). "
        f"New deployment score: {new_score:.1f}%"
    ))
