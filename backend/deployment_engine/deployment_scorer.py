"""
Deployment scoring helpers for the readiness evaluator.
(deployment_engine/deployment_scorer.py)

Provides:
  - compute_weighted_score()  — weighted average across ReadinessCheck list
  - determine_verdict()       — ready / conditional / not_ready
  - build_recommendation_text() — human-readable summary with actionable advice
"""

from typing import List

from models.job import ReadinessCheck


# ---------------------------------------------------------------------------
# Weighted score computation
# ---------------------------------------------------------------------------

def compute_weighted_score(checks: List[ReadinessCheck]) -> float:
    """
    Compute overall deployment score as a weighted average.

    Each ReadinessCheck carries a weight (% contribution) and a score (0-100).
    Returns rounded overall score on [0, 100].
    """
    total_weight = sum(c.weight for c in checks)
    if total_weight == 0:
        return 0.0
    raw = sum(c.score * c.weight for c in checks) / total_weight
    return round(raw, 2)


# ---------------------------------------------------------------------------
# Verdict determination
# ---------------------------------------------------------------------------

def determine_verdict(score: float) -> str:
    """
    Map overall score to a deployment verdict.

      >= 80  ->  ready          (safe to deploy)
      >= 60  ->  conditional    (deploy with caution)
       < 60  ->  not_ready      (must fix before deployment)
    """
    if score >= 80:
        return "ready"
    elif score >= 60:
        return "conditional"
    else:
        return "not_ready"


# ---------------------------------------------------------------------------
# Recommendation text builder
# ---------------------------------------------------------------------------

def build_recommendation_text(
    checks: List[ReadinessCheck],
    score: float,
    verdict: str,
) -> str:
    """
    Produce a human-readable recommendation paragraph.

    Mentions the overall score, verdict, and lists failing checks with
    actionable guidance.
    """
    failed = [c for c in checks if not c.passed]
    failed_names = [c.name for c in failed]

    if verdict == "ready":
        base = (
            f"Project is deployment-ready with a readiness score of {score:.1f}%. "
            "All major quality gates have been passed."
        )
        if failed_names:
            base += (
                f" Minor attention areas: {', '.join(failed_names)}."
            )
        return base

    elif verdict == "conditional":
        issues = ", ".join(failed_names) if failed_names else "some checks"
        return (
            f"Project may be deployed with caution (score {score:.1f}%). "
            f"Address before production release: {issues}. "
            "Review individual check details for remediation steps."
        )

    else:  # not_ready
        issues = ", ".join(failed_names) if failed_names else "multiple checks"
        suggestions = []
        for c in failed:
            if "Coverage" in c.name:
                suggestions.append("increase test coverage to at least 80%")
            elif "Security" in c.name:
                suggestions.append("resolve critical/high security findings")
            elif "Build" in c.name or "Quality" in c.name:
                suggestions.append("fix build failures and ensure clean compilation")
            elif "Stability" in c.name:
                suggestions.append("fix failing tests to achieve >= 95% pass rate")
            elif "Documentation" in c.name:
                suggestions.append("add a README with setup and usage instructions")

        advice = "; ".join(suggestions) if suggestions else "address failing checks"
        return (
            f"Project is not deployment-ready (score {score:.1f}%). "
            f"Critical gaps: {issues}. "
            f"Recommended actions: {advice}."
        )
