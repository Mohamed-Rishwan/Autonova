"""
Phase 1 - Upload Routes

All three endpoints:
  1. Save uploaded content to workspace input_staging/
  2. Return job_id immediately (202 Accepted)
  3. Trigger run_ingestion() as a FastAPI BackgroundTask
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from fastapi import APIRouter, BackgroundTasks, UploadFile, File, HTTPException, Body

from models.job import create_job, update_job, JobStatus
from services.workspace import create_workspace, get_input_path, append_log
from services.ingestion import run_ingestion

router = APIRouter(prefix="", tags=["upload"])

# Directories to skip when receiving uploaded files — prevents saving
# node_modules, build artifacts, IDE files, etc.
_UPLOAD_SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", "bin", "obj",
    ".gradle", ".mvn", "coverage", ".nyc_output",
    ".idea", ".vscode", ".vs",
}

# File size limits (bytes)
_MAX_FILE_SIZE = 50 * 1024 * 1024       # 50 MB per individual file
_MAX_ZIP_SIZE = 200 * 1024 * 1024       # 200 MB for ZIP uploads


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _file_in_skip_dir(filename: str) -> bool:
    """Return True if any path component of filename is a skip directory."""
    parts = filename.replace("\\", "/").split("/")
    return any(p in _UPLOAD_SKIP_DIRS for p in parts)


@router.post("/upload-folder", status_code=202)
async def upload_folder(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    job = create_job(input_type="folder", input_name="uploaded_folder")
    ws = create_workspace(job.id)
    input_path = get_input_path(job.id)

    saved = 0
    skipped = 0
    for upload in files:
        filename = upload.filename or f"file_{saved}"
        # Security: reject path traversal
        if filename.startswith("/") or ".." in filename.split("/"):
            from services.security_reporter import log_security_event
            log_security_event(
                job_id=job.id,
                file=filename,
                issue="Folder uploads were vulnerable to path traversal attacks where malicious filenames containing absolute paths or .. shortcuts could overwrite arbitrary files.",
                fix_applied="Added a validation check if filename.startswith('/') or '..' in filename.split('/'): that skips unsafe files.",
                explanation="Rejecting unsafe filenames prevents escaping the designated directory and blocks arbitrary file overwrite.",
                status="FIXED"
            )
            skipped += 1
            continue
        # Skip dependency/build directories (node_modules etc.)
        if _file_in_skip_dir(filename):
            skipped += 1
            continue
        dest = input_path / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            content = await upload.read()
            if len(content) > _MAX_FILE_SIZE:
                skipped += 1
                continue
            dest.write_bytes(content)
            saved += 1
        except Exception:
            skipped += 1
            continue

    if saved == 0:
        raise HTTPException(status_code=400, detail="No safe files could be saved.")

    job.status = JobStatus.UPLOADED
    job.workspace_path = str(ws)
    job.current_stage = "uploaded"
    update_job(job)
    append_log(job.id, f"{_ts()} [UPLOAD] {saved} files received ({skipped} skipped), ingestion queued.")

    background_tasks.add_task(run_ingestion, job.id)

    return {
        "job_id": job.id,
        "files_received": saved,
        "files_skipped": skipped,
        "status": job.status,
        "message": "Ingestion started in background.",
    }


@router.post("/upload-zip", status_code=202)
async def upload_zip(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    fname = (file.filename or "upload.zip").lower()
    if not fname.endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip files are accepted.")

    job = create_job(input_type="zip", input_name=file.filename or "upload.zip")
    ws = create_workspace(job.id)
    input_path = get_input_path(job.id)

    zip_dest = input_path / (file.filename or "upload.zip")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded ZIP file is empty.")
    if len(content) > _MAX_ZIP_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"ZIP file exceeds maximum size of {_MAX_ZIP_SIZE // (1024*1024)} MB.",
        )
    zip_dest.write_bytes(content)

    job.status = JobStatus.UPLOADED
    job.workspace_path = str(ws)
    job.current_stage = "uploaded"
    update_job(job)
    append_log(job.id, f"{_ts()} [UPLOAD] ZIP saved ({len(content):,} bytes), extraction queued.")

    background_tasks.add_task(run_ingestion, job.id)

    return {
        "job_id": job.id,
        "file_size_bytes": len(content),
        "status": job.status,
        "message": "ZIP extraction started in background.",
    }


@router.post("/upload-repo", status_code=202)
async def upload_repo(
    background_tasks: BackgroundTasks,
    payload: dict = Body(...),
):
    url: str = payload.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="Missing 'url' field.")
    if not (url.startswith("https://") or url.startswith("http://") or url.startswith("git@")):
        raise HTTPException(status_code=400, detail="URL must start with https://, http://, or git@")

    job = create_job(input_type="repo", input_name=url)
    ws = create_workspace(job.id)

    job.status = JobStatus.UPLOADED
    job.workspace_path = str(ws)
    job.current_stage = "uploaded"
    update_job(job)
    append_log(job.id, f"{_ts()} [UPLOAD] Repo URL accepted: {url}")

    background_tasks.add_task(run_ingestion, job.id)

    return {
        "job_id": job.id,
        "repo_url": url,
        "status": job.status,
        "message": "Git clone started in background.",
    }
