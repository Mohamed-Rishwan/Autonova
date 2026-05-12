"""
Phase 1 - Project Upload / Ingestion Service

Handles all three input types as async background tasks:
  - folder  : copy files from input_staging/ -> input_project/
  - zip     : extract archive from input_staging/ -> input_project/
  - repo    : git clone URL -> input_project/

On success, transitions job to ANALYZING and chains to Phase 2
(analyzer.ast_parser.run_analysis).
"""

import asyncio
import json
import os
import shutil
import stat
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from models.job import get_job, update_job, JobStatus
from services.workspace import (
    get_input_path,
    get_extracted_path,
    get_workspace_path,
    append_log,
)


# ---------------------------------------------------------------------------
# Skip dirs — never part of user source code
# ---------------------------------------------------------------------------

_SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", "bin", "obj",
    ".gradle", ".mvn", "coverage", ".nyc_output",
    ".idea", ".vscode", ".vs",
}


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


def _iter_files_safe(root: Path):
    """
    Safely iterate all regular files under root using os.walk.

    - Skips directories in _SKIP_DIRS entirely (prevents descending into them)
    - onerror=lambda e: None silently ignores any OS errors (WinError 1920 etc.)
    - Yields Path objects for every accessible file
    """
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        # Prune skip dirs in-place so os.walk never descends into them
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue


def _should_skip_rel(rel_parts) -> bool:
    """Return True if any component of the relative path is a skip dir."""
    return any(p in _SKIP_DIRS for p in rel_parts)


# ---------------------------------------------------------------------------
# Folder ingestion
# ---------------------------------------------------------------------------

def _ingest_folder_sync(job_id: str) -> int:
    """
    Copy all files from input_staging/ -> input_project/.
    Skips dependency directories (node_modules, __pycache__, .git, etc.)
    Strips any common single top-level directory prefix so that
    input_staging/myproject/src/main.py becomes input_project/src/main.py.
    Returns file count.
    """
    src = get_input_path(job_id)       # input_staging/
    dst = get_extracted_path(job_id)   # input_project/

    # Collect all safe files
    all_files = list(_iter_files_safe(src))

    if not all_files:
        raise ValueError(
            "Uploaded folder contains no usable files "
            "(all files are in dependency directories like node_modules, or folder is empty)."
        )

    # Detect a common root prefix to strip.
    # Only strip if EVERY file has a subdirectory component (len > 1),
    # and they all share the same top-level directory name.
    # This prevents treating a bare filename like "calculator.py" as a prefix.
    all_parts = [f.relative_to(src).parts for f in all_files]
    strip_prefix: Optional[str] = None
    if all_parts and all(len(p) > 1 for p in all_parts):
        first_dirs = {parts[0] for parts in all_parts}
        if len(first_dirs) == 1:
            strip_prefix = first_dirs.pop()

    copied = 0
    for file_path in all_files:
        rel = file_path.relative_to(src)
        parts = rel.parts
        if strip_prefix and parts[0] == strip_prefix:
            parts = parts[1:]
        if not parts:
            continue
        dest = dst.joinpath(*parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(file_path, dest)
            copied += 1
        except (OSError, PermissionError):
            continue

    return copied


async def _ingest_folder(job_id: str) -> None:
    _log(job_id, "[INGESTION] Copying folder files to workspace...")
    count = await asyncio.to_thread(_ingest_folder_sync, job_id)
    _log(job_id, f"[INGESTION] Folder ingestion complete: {count} files copied.")


# ---------------------------------------------------------------------------
# ZIP ingestion
# ---------------------------------------------------------------------------

def _ingest_zip_sync(job_id: str) -> int:
    """
    Find the first .zip in input_staging/ and extract it to input_project/.
    Strips a common single top-level directory prefix if present.
    Returns file count.
    """
    input_path = get_input_path(job_id)
    dst = get_extracted_path(job_id)

    zip_files = list(input_path.glob("*.zip"))
    if not zip_files:
        raise ValueError("No ZIP file found in input directory.")
    zip_path = zip_files[0]

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = zf.namelist()
            if not members:
                raise ValueError("ZIP archive is empty.")

            # Security: prevent path traversal
            dst_resolved = dst.resolve()
            for member in members:
                member_path = (dst / member).resolve()
                if not str(member_path).startswith(str(dst_resolved)):
                    from services.security_reporter import log_security_event
                    log_security_event(
                        job_id=job_id,
                        file=member,
                        issue="ZIP archive extractions were vulnerable to path traversal attacks allowing arbitrary file overwrites via parent directory references.",
                        fix_applied="Added strict path resolution checks using dst.resolve() and .startswith() before extracting each ZIP archive member.",
                        explanation="Resolving both the destination and member paths ensures the extracted file is bounded within the intended base directory.",
                        status="FIXED"
                    )
                    raise ValueError(f"Path traversal attempt detected: {member}")

            # Detect common top-level prefix to strip
            top_dirs = {m.split("/")[0] for m in members if "/" in m}
            strip_prefix: Optional[str] = None
            if len(top_dirs) == 1:
                prefix = top_dirs.pop()
                if all(m == prefix or m.startswith(prefix + "/") for m in members):
                    strip_prefix = prefix

            count = 0
            for member in members:
                info = zf.getinfo(member)
                if info.is_dir():
                    continue

                rel = member
                if strip_prefix and rel.startswith(strip_prefix + "/"):
                    rel = rel[len(strip_prefix) + 1:]
                if not rel:
                    continue

                # Skip dependency/system directories inside ZIP
                rel_parts = rel.replace("\\", "/").split("/")
                if any(p in _SKIP_DIRS for p in rel_parts):
                    continue

                dest = dst / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with zf.open(info) as src_f, open(dest, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
                    count += 1
                except (OSError, PermissionError):
                    continue

    except zipfile.BadZipFile:
        raise ValueError("The uploaded file is not a valid ZIP archive.")

    return count


async def _ingest_zip(job_id: str) -> None:
    _log(job_id, "[INGESTION] Extracting ZIP archive...")
    count = await asyncio.to_thread(_ingest_zip_sync, job_id)
    _log(job_id, f"[INGESTION] ZIP extraction complete: {count} files extracted.")


# ---------------------------------------------------------------------------
# Git clone ingestion
# ---------------------------------------------------------------------------

def _clone_repo_sync(job_id: str, url: str) -> int:
    """
    Clone the Git repository to input_project/.
    Returns the number of files in the cloned repo.
    """
    dst = get_extracted_path(job_id)
    def _force_remove(func, path, _):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    # Clear any existing contents (previous run may have left read-only .git files)
    if dst.exists():
        shutil.rmtree(dst, onerror=_force_remove)
    dst.mkdir(parents=True, exist_ok=True)

    try:
        _log(job_id, f"[INGESTION] Cloning {url} (shallow, timeout=120s)...")
        result = subprocess.run(
            ["git", "clone", "--depth=1", "--", url, str(dst)],
            timeout=120,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise ValueError(f"Git clone failed: {result.stderr.strip()}")
    except subprocess.TimeoutExpired:
        raise ValueError("Git clone timed out after 120s")
    except Exception as e:
        raise ValueError(f"Git clone error: {e}")

    git_dir = dst / ".git"
    if git_dir.exists():
        shutil.rmtree(git_dir, onerror=_force_remove)

    count = sum(1 for _ in _iter_files_safe(dst))
    return count


async def _clone_repo(job_id: str, url: str) -> None:
    _log(job_id, f"[INGESTION] Starting Git clone: {url}")
    count = await asyncio.to_thread(_clone_repo_sync, job_id, url)
    _log(job_id, f"[INGESTION] Repository cloned: {count} files.")


# ---------------------------------------------------------------------------
# Orchestrator - called as FastAPI BackgroundTask
# ---------------------------------------------------------------------------

async def run_ingestion(job_id: str) -> None:
    """
    Phase 1 entry point. Called as a background task after upload.
    On success, transitions job to ANALYZING and chains to Phase 2
    (analyzer.ast_parser.run_analysis).
    On failure, transitions to FAILED.
    """
    job = get_job(job_id)
    if not job:
        return

    _log(job_id, f"[INGESTION] Pipeline started - input_type={job.input_type}, input={job.input_name}")

    try:
        if job.input_type == "folder":
            await _ingest_folder(job_id)
        elif job.input_type == "zip":
            await _ingest_zip(job_id)
        elif job.input_type == "repo":
            await _clone_repo(job_id, job.input_name)
        else:
            raise ValueError(f"Unknown input_type: '{job.input_type}'")

        # Summarise extracted project using safe iteration
        extracted = get_extracted_path(job_id)
        file_count = sum(1 for _ in _iter_files_safe(extracted))
        _log(job_id, f"[INGESTION] Workspace ready - {file_count} files in input_project/")

        # Detect languages (quick scan by extension)
        ext_lang_map = {
            ".py": "Python", ".java": "Java", ".js": "JavaScript",
            ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
            ".c": "C", ".h": "C",
        }
        lang_set = set()
        ext_counts = {}
        for f in _iter_files_safe(extracted):
            ext = f.suffix.lower()
            ext_counts[ext] = ext_counts.get(ext, 0) + 1
            if ext in ext_lang_map:
                lang_set.add(ext_lang_map[ext])

        # Save project_metadata.json
        ws = get_workspace_path(job_id)
        metadata = {
            "job_id": job_id,
            "input_type": job.input_type,
            "input_name": job.input_name,
            "file_count": file_count,
            "languages_detected": sorted(lang_set),
            "extension_counts": ext_counts,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        (ws / "project_metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )

        # Save language_map.json
        lang_files = {}
        for f in _iter_files_safe(extracted):
            if f.suffix.lower() in ext_lang_map:
                lang = ext_lang_map[f.suffix.lower()]
                lang_files.setdefault(lang, []).append(
                    str(f.relative_to(extracted)).replace("\\", "/")
                )
        (ws / "language_map.json").write_text(
            json.dumps(lang_files, indent=2), encoding="utf-8"
        )

        _log(job_id, f"[INGESTION] Languages detected: {sorted(lang_set)}")

        # Run dependency scanning before advancing to analysis
        try:
            from services.dependency_scanner import scan_dependencies
            await scan_dependencies(job_id)
        except Exception as dep_exc:
            _log(job_id, f"[DEPENDENCY] Scanner error (non-fatal): {dep_exc}")

        # Advance to Phase 2 (Code Analysis)
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            job.status = JobStatus.ANALYZING
            job.current_stage = "analyzing"
            job.languages = sorted(lang_set)
            update_job(job)
            _log(job_id, "[INGESTION] Handoff -> ANALYZING (Phase 2)")
            from analyzer.ast_parser import run_analysis
            await run_analysis(job_id)

    except Exception as exc:
        _fail(job_id, str(exc))
