"""
Phase 13 - Artifact Packaging
(services/package_artifacts.py)

Creates the final downloadable artifact by packaging:
  - final_project/        -- improved source, reports, logs, function intelligence
  - generated_tests/      -- AI-generated test files
  - coverage_reports/     -- coverage data
  - security_reports/     -- security scan results
  - deployment_report/    -- deployment readiness report
  - documentation/        -- generated documentation
  - intent_registry/      -- function intent data
  - behavior_registry/    -- function behavior data
  - logs/                 -- pipeline execution logs

ZIP filename: autonova_output.zip
Transitions: PACKAGING -> COMPLETED
"""

import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from models.job import get_job, update_job, JobStatus
from services.workspace import (
    get_workspace_path, get_final_path, get_reports_path,
    get_extracted_path, get_intent_registry_path,
    get_behavior_registry_path, get_iterations_path,
    append_log,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _copy_dir_if_exists(src: Path, dest: Path) -> bool:
    """Copy a directory tree if it exists. Returns True if copied."""
    if src.exists() and any(src.iterdir()):
        if dest.exists():
            shutil.rmtree(str(dest))
        shutil.copytree(str(src), str(dest))
        return True
    return False


def _copy_file_if_exists(src: Path, dest: Path) -> bool:
    """Copy a single file if it exists. Returns True if copied."""
    if src.exists() and src.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dest))
        return True
    return False


# ---------------------------------------------------------------------------
# Staging: collect all artifacts into a staging directory
# ---------------------------------------------------------------------------

def _stage_artifacts(job_id: str, ws: Path, staging: Path) -> None:
    """
    Collect all deliverable artifacts into a flat staging directory
    that will be zipped into autonova_output.zip.
    """
    staging.mkdir(parents=True, exist_ok=True)

    final_dir = get_final_path(job_id)
    reports_dir = get_reports_path(job_id)

    # 1. final_project/ -- the assembled final output (source + reports + logs + docs)
    _copy_dir_if_exists(final_dir, staging / "final_project")

    # 2. generated_tests/ -- copy from final_project if present, else from workspace
    gen_tests_src = final_dir / "generated_tests"
    if not gen_tests_src.exists():
        gen_tests_src = ws / "generated_tests"
    _copy_dir_if_exists(gen_tests_src, staging / "generated_tests")

    # 3. coverage_reports/ -- extract coverage-related files from reports
    cov_dest = staging / "coverage_reports"
    cov_dest.mkdir(exist_ok=True)
    for name in ("coverage_report.json", "test_report.json"):
        src = reports_dir / name
        _copy_file_if_exists(src, cov_dest / name)
    # Also check execution_results
    exec_dir = ws / "execution_results"
    if exec_dir.exists():
        for f in exec_dir.glob("*coverage*"):
            _copy_file_if_exists(f, cov_dest / f.name)

    # 4. security_reports/ -- security scan results
    sec_dest = staging / "security_reports"
    sec_dest.mkdir(exist_ok=True)
    _copy_file_if_exists(reports_dir / "security_report.json", sec_dest / "security_report.json")
    _copy_file_if_exists(reports_dir / "frontend_security_events.json", sec_dest / "frontend_security_events.json")

    # 5. deployment_report/ -- deployment readiness
    deploy_dest = staging / "deployment_report"
    deploy_dest.mkdir(exist_ok=True)
    for name in ("deployment_readiness.json", "readiness_report.json"):
        _copy_file_if_exists(reports_dir / name, deploy_dest / name)

    # 6. documentation/ -- generated docs
    doc_src = ws / "documentation"
    _copy_dir_if_exists(doc_src, staging / "documentation")
    # Also copy project_documentation.md from reports
    _copy_file_if_exists(
        reports_dir / "project_documentation.md",
        staging / "documentation" / "project_documentation.md",
    )

    # 7. intent_registry/
    _copy_dir_if_exists(
        get_intent_registry_path(job_id),
        staging / "intent_registry",
    )

    # 8. behavior_registry/
    _copy_dir_if_exists(
        get_behavior_registry_path(job_id),
        staging / "behavior_registry",
    )

    # 9. logs/ -- pipeline logs
    logs_src = ws / "logs"
    _copy_dir_if_exists(logs_src, staging / "logs")

    # 10. Manifest file
    job = get_job(job_id)
    manifest = {
        "job_id": job_id,
        "packaged_at": datetime.now(timezone.utc).isoformat(),
        "status": job.status.value if job else "unknown",
        "input_type": job.input_type if job else "",
        "input_name": job.input_name if job else "",
        "languages": job.languages if job else [],
        "contents": [
            d.name for d in sorted(staging.iterdir()) if d.is_dir()
        ],
    }
    manifest_path = staging / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2), encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# ZIP creation
# ---------------------------------------------------------------------------

def _create_zip(staging: Path, zip_path: Path) -> Path:
    """Create a ZIP archive from the staging directory."""
    import os as _os
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in _os.walk(str(staging), onerror=lambda e: None):
            for fname in filenames:
                try:
                    f = Path(dirpath) / fname
                    arcname = f.relative_to(staging.parent)
                    zf.write(str(f), str(arcname).replace("\\", "/"))
                except Exception:
                    continue
    return zip_path


# ---------------------------------------------------------------------------
# Async orchestrator
# ---------------------------------------------------------------------------

async def package_artifacts(job_id: str) -> None:
    """
    Phase 13 entry point. Called after report generation.
    Packages all artifacts into autonova_output.zip.
    Transitions: PACKAGING -> COMPLETED
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 13 status
    job.status = JobStatus.PACKAGING
    job.current_stage = "packaging"
    update_job(job)
    _log(job_id, "[PACKAGE] Artifact packaging started...")

    ws = get_workspace_path(job_id)
    staging = ws / "autonova_output"
    zip_path = ws / "autonova_output.zip"

    # ---- Clean previous staging ----
    if staging.exists():
        shutil.rmtree(str(staging))
    if zip_path.exists():
        zip_path.unlink()

    # ---- Stage all artifacts ----
    try:
        _stage_artifacts(job_id, ws, staging)
        dir_count = sum(1 for d in staging.iterdir() if d.is_dir())
        import os as _os2
        file_count = sum(1 for dp, dns, fns in _os2.walk(str(staging), onerror=lambda e: None) for _ in fns)
        _log(job_id, f"[PACKAGE] Staged {file_count} files across {dir_count} directories.")
    except Exception as exc:
        _log(job_id, f"[PACKAGE] Staging error: {exc}")

    # ---- Create ZIP ----
    try:
        _create_zip(staging, zip_path)
        size_kb = round(zip_path.stat().st_size / 1024, 1)
        _log(job_id, f"[PACKAGE] autonova_output.zip created ({size_kb} KB)")
    except Exception as exc:
        _log(job_id, f"[PACKAGE] ZIP creation error: {exc}")

    # ---- Clean up staging directory ----
    try:
        if staging.exists():
            shutil.rmtree(str(staging))
    except Exception:
        pass  # non-critical

    # ---- Transition to COMPLETED ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    job.status = JobStatus.COMPLETED
    job.current_stage = "completed"
    update_job(job)
    _log(job_id, "[PACKAGE] Job COMPLETED. Download autonova_output.zip ready.")
