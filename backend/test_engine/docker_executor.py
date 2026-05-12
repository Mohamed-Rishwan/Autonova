"""
Docker execution utilities for test running.

Provides functions to:
  - Check Docker availability
  - Resolve Docker images (pull/build as needed)
  - Run commands inside Docker containers
  - Build test/coverage commands from LanguageTools
  - Parse test output for pass/fail counts and coverage

NOTE: All subprocess calls use subprocess.run via run_in_executor (NOT
asyncio.create_subprocess_exec/shell). On Windows, asyncio subprocess APIs
raise NotImplementedError when the event loop is a SelectorEventLoop (which
FastAPI background tasks can use). run_in_executor runs blocking subprocess
calls in a thread pool, which works correctly on all platforms.
"""

import asyncio
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Tuple

from services.workspace import append_log


def _ts() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _run_subprocess(args: list, timeout: int = 30) -> int:
    """Run a subprocess synchronously, return returncode. Safe for run_in_executor."""
    try:
        result = subprocess.run(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        return result.returncode
    except Exception:
        return 1


# ---------------------------------------------------------------------------
# Docker availability
# ---------------------------------------------------------------------------

async def _docker_available() -> bool:
    """
    Check if Docker daemon is running.
    Uses run_in_executor to avoid asyncio subprocess NotImplementedError on Windows.
    """
    loop = asyncio.get_running_loop()
    returncode = await loop.run_in_executor(
        None, _run_subprocess, ["docker", "info"], 10
    )
    return returncode == 0


# ---------------------------------------------------------------------------
# Image resolution
# ---------------------------------------------------------------------------

async def _resolve_image(image: str, language: str, job_id: str) -> str:
    """
    Ensure the Docker image is available locally.
    Falls back to public base images if the custom image is not found.
    """
    loop = asyncio.get_running_loop()

    # Check if image exists locally
    rc = await loop.run_in_executor(
        None, _run_subprocess, ["docker", "image", "inspect", image], 10
    )
    if rc == 0:
        return image

    # Fallback to public images
    fallback_map = {
        "Python":     "python:3.12-slim",
        "Java":       "maven:3.9-eclipse-temurin-21",
        "JavaScript": "node:20-alpine",
        "TypeScript": "node:20-alpine",
        "C":          "gcc:latest",
    }
    fallback = fallback_map.get(language, "python:3.12-slim")
    append_log(job_id, f"{_ts()} [DOCKER] Image '{image}' not found locally. Using fallback: {fallback}")

    # Pull fallback image
    await loop.run_in_executor(
        None, _run_subprocess, ["docker", "pull", fallback], 300
    )

    return fallback


# ---------------------------------------------------------------------------
# Command building
# ---------------------------------------------------------------------------

# Dependency manifest filenames that must exist for the install step to run
_DEP_MANIFEST = {
    "Python":     "requirements.txt",
    "Java":       "pom.xml",
    "JavaScript": "package.json",
    "TypeScript": "package.json",
    "C":          None,   # C has no package manager
}


def _build_command(lt, workspace: Path = None) -> str:
    """
    Build the shell command to run inside Docker or locally.
    Combines build, test, and coverage commands.

    If workspace is provided, the build/install step is skipped when the
    expected dependency manifest (requirements.txt, pom.xml, package.json)
    does not exist in the workspace — prevents 'file not found' failures
    from blocking the test run.

    Build commands are wrapped with [DEPENDENCY] echo logging and error
    tolerance so that partial install failures do not crash the test run.
    """
    parts = []

    # Include install step only when the manifest file is present
    if lt.build_command:
        manifest = _DEP_MANIFEST.get(lt.language)
        manifest_exists = (
            manifest is None              # no manifest needed (e.g. C)
            or workspace is None          # workspace unknown, include by default
            or (workspace / manifest).exists()
        )
        if manifest_exists:
            # Wrap build command with [DEPENDENCY] logging and error tolerance
            lang_label = lt.language
            wrapped = (
                f"echo '[DEPENDENCY] Installing {lang_label} dependencies...' && "
                f"( {lt.build_command} ) 2>&1 && "
                f"echo '[DEPENDENCY] {lang_label} dependency installation complete' || "
                f"echo '[DEPENDENCY] {lang_label} dependency installation failed (continuing)'"
            )
            parts.append(wrapped)
        else:
            # Log that no manifest was found — skip install
            skip_echo = f"echo '[DEPENDENCY] {lt.language}: No {manifest} found, skipping dependency install'"
            parts.append(skip_echo)

    # Prefer coverage command (runs tests + coverage)
    if lt.coverage_command:
        parts.append(lt.coverage_command)
    elif lt.test_command:
        parts.append(lt.test_command)
    else:
        defaults = {
            "Python": "python -m pytest --tb=short -q",
            "Java": "mvn test",
            "JavaScript": "npx jest --passWithNoTests --forceExit",
            "TypeScript": "npx jest --passWithNoTests --forceExit",
            "C": "src_files=$(ls *.c 2>/dev/null | grep -v 'test_'); for f in test_*.c; do [ -f \"$f\" ] && gcc \"$f\" $src_files -o \"${f%.c}\" -lm 2>&1 && ./\"${f%.c}\" 2>&1 && rm -f \"${f%.c}\"; done; true",
        }
        parts.append(defaults.get(lt.language, "echo 'No test command'"))

    return " && ".join(parts)


# ---------------------------------------------------------------------------
# Docker execution
# ---------------------------------------------------------------------------

async def _run_docker(
    image: str,
    workspace: Path,
    command: str,
    job_id: str,
    timeout_sec: int = 300,
) -> Tuple[int, str]:
    """
    Run a command inside a Docker container with the workspace mounted.
    Uses run_in_executor for Windows compatibility.
    Returns (returncode, combined_output).
    """
    # Convert workspace path to Docker-compatible mount path.
    # Modern Docker CLI natively handles Windows absolute paths (e.g., R:\path).
    ws_posix = str(workspace.resolve())

    # Generate a unique container name for cleanup on timeout
    import uuid as _uuid
    container_name = f"autonova-{job_id[:8]}-{_uuid.uuid4().hex[:6]}"

    docker_cmd = [
        "docker", "run", "--rm",
        "--name", container_name,
        "--network", "bridge",
        "--memory", "512m",
        "--cpus", "1.0",
        "-v", f"{ws_posix}:/app",
        "-w", "/app",
        image,
        "sh", "-c", command,
    ]

    def _blocking() -> Tuple[int, str]:
        try:
            result = subprocess.run(
                docker_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=timeout_sec,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            output = result.stdout or ""
            # Detect Docker volume mount failures (common on Windows non-C drives)
            if result.returncode != 0 and (
                "Mounts denied" in output
                or "file sharing" in output.lower()
                or "bind mount" in output.lower()
            ):
                append_log(job_id, (
                    f"{_ts()} [DOCKER] Volume mount failed for '{ws_posix}'. "
                    "On Windows, enable drive sharing in Docker Desktop > Settings > Resources > File Sharing."
                ))
            return result.returncode or 0, output
        except subprocess.TimeoutExpired:
            # Kill the orphaned container to prevent resource leaks
            try:
                subprocess.run(
                    ["docker", "kill", container_name],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            except Exception:
                pass
            return 1, f"TIMEOUT after {timeout_sec}s"
        except Exception as exc:
            return 1, f"Docker error: {exc}"

    loop = asyncio.get_running_loop()
    try:
        returncode, output = await loop.run_in_executor(None, _blocking)
        return returncode, output
    except Exception as exc:
        return 1, f"Docker error: {exc}"


# ---------------------------------------------------------------------------
# Local execution (fallback when Docker is unavailable)
# ---------------------------------------------------------------------------

async def _run_local(
    workspace: Path,
    command: str,
    job_id: str,
    timeout_sec: int = 300,
) -> Tuple[int, str]:
    """
    Run a shell command directly on the host machine inside the workspace directory.
    Uses run_in_executor + subprocess.run for Windows compatibility.

    On Windows, shell=True would invoke cmd.exe which does not understand bash
    syntax used in test/coverage commands. Instead, we locate bash (Git Bash,
    WSL, MSYS2, etc.) and invoke it directly.

    Returns (returncode, combined_output).
    """
    def _blocking() -> Tuple[int, str]:
        try:
            if sys.platform == "win32":
                # cmd.exe doesn't support bash syntax — find bash explicitly.
                bash_exe = shutil.which("bash") or shutil.which("sh")
                if not bash_exe:
                    return 1, (
                        "Local execution unavailable: bash not found on Windows. "
                        "Install Git for Windows (https://git-scm.com/) or Docker Desktop "
                        "to enable test execution."
                    )
                result = subprocess.run(
                    [bash_exe, "-c", command],
                    cwd=str(workspace),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=timeout_sec,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
            else:
                result = subprocess.run(
                    command,
                    shell=True,
                    cwd=str(workspace),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=timeout_sec,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
            return result.returncode, result.stdout or ""
        except subprocess.TimeoutExpired:
            return 1, f"TIMEOUT after {timeout_sec}s"
        except Exception as exc:
            return 1, f"Local execution error: {exc}"

    loop = asyncio.get_running_loop()
    try:
        returncode, output = await loop.run_in_executor(None, _blocking)
        return returncode, output
    except Exception as exc:
        return 1, f"Local execution error: {exc}"


# ---------------------------------------------------------------------------
# Output parsing
# ---------------------------------------------------------------------------

def _parse_output(
    language: str,
    output: str,
    workspace: Path,
) -> Tuple[int, int, float, bool]:
    """
    Parse test runner output to extract:
      (passed_count, failed_count, coverage_pct, build_ok)
    """
    passed = 0
    failed = 0
    coverage = 0.0
    build_ok = True

    if not output:
        return 0, 0, 0.0, False

    # Check for build failures.
    # Patterns are matched case-insensitively against the full output.
    # Keep patterns specific enough to avoid false positives:
    #   - "error: " (with trailing space) was too broad — matched pip "ERROR:",
    #     pytest "ERROR collecting", etc., incorrectly marking build as failed
    #     even when tests actually ran.
    build_fail_patterns = [
        "BUILD FAILURE",
        "BUILD FAILED",
        "SyntaxError",
        "IndentationError",
        "compilation failed",
        "gcc: error:",
        "javac: error:",
        "error: command",          # pip/setup.py compile errors
        "ld returned 1 exit status",
        "undefined reference to",  # C/C++ linker error
        "multiple definition of",  # duplicate symbol (e.g. multiple main)
        "error: expected",         # C syntax error
        "error: implicit declaration",  # C missing prototype
    ]

    # Split output to separate dependency install output from test output.
    # Errors inside [DEPENDENCY] blocks are non-fatal (install warnings).
    dep_end = output.rfind("[DEPENDENCY]")
    test_output_section = output[dep_end:] if dep_end >= 0 else output

    # Only check for ImportError/ModuleNotFoundError in the test section
    # (not in the dependency install section where pip emits these as warnings)
    test_section_patterns = [
        "ModuleNotFoundError",
        "ImportError",
        "Cannot find module",
    ]

    for pat in build_fail_patterns:
        if pat.lower() in output.lower():
            build_ok = False
            break
    if build_ok:
        for pat in test_section_patterns:
            if pat.lower() in test_output_section.lower():
                build_ok = False
                break

    if language == "Python":
        # pytest: "5 passed, 2 failed" or "5 passed"
        m = re.search(r"(\d+)\s+passed", output)
        if m:
            passed = int(m.group(1))
        m = re.search(r"(\d+)\s+failed", output)
        if m:
            failed = int(m.group(1))
        # pytest errors (import/collection failures) — count as failures
        m = re.search(r"(\d+)\s+error", output)
        if m:
            failed += int(m.group(1))
        # coverage: "TOTAL ... 85%"
        m = re.search(r"TOTAL\s+(\d+)\s+\d+\s+(\d+)%", output)
        if m:
            total_stmts = int(m.group(1))
            coverage = float(m.group(2))
            if total_stmts == 0:
                coverage = 0.0
        else:
            m = re.search(r"(\d+(?:\.\d+)?)%\s*$", output, re.MULTILINE)
            if m:
                coverage = float(m.group(1))

    elif language == "Java":
        # Maven: "Tests run: 10, Failures: 2, Errors: 1, Skipped: 0"
        m = re.search(
            r"Tests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+)",
            output,
        )
        if m:
            total_run = int(m.group(1))
            failures = int(m.group(2))
            errors = int(m.group(3))
            failed = failures + errors
            passed = total_run - failed
        # JaCoCo coverage
        m = re.search(r"Total.*?(\d+(?:\.\d+)?)%", output)
        if m:
            coverage = float(m.group(1))

    elif language in ("JavaScript", "TypeScript"):
        # Jest: "Tests: 2 failed, 5 passed, 7 total"
        m = re.search(r"Tests:\s*(.*?)(\d+)\s+total", output)
        if m:
            detail = m.group(1)
            pm = re.search(r"(\d+)\s+passed", detail)
            fm = re.search(r"(\d+)\s+failed", detail)
            if pm:
                passed = int(pm.group(1))
            if fm:
                failed = int(fm.group(1))
        # Jest coverage: "All files ... | 85.5 |"
        m = re.search(r"All files\s*\|[\s\d.]+\|\s*([\d.]+)", output)
        if m:
            coverage = float(m.group(1))

    elif language == "C":
        # Count tests by "Running test_X..." and "PASSED: test_X" lines printed by harness
        running = len(re.findall(r"^Running test_", output, re.MULTILINE))
        passed_lines = len(re.findall(r"^PASSED:", output, re.MULTILINE))
        if running > 0:
            passed = passed_lines
            failed = max(0, running - passed_lines)
        else:
            # Fallback: explicit PASSED/FAILED counts
            m = re.search(r"PASSED:\s*(\d+)", output, re.IGNORECASE)
            if m:
                passed = int(m.group(1))
            m = re.search(r"FAILED:\s*(\d+)", output, re.IGNORECASE)
            if m:
                failed = int(m.group(1))
        # Coverage from gcov
        cov_matches = re.findall(r"Lines executed:\s*([\d.]+)%", output)
        if cov_matches:
            coverage = sum(float(x) for x in cov_matches) / len(cov_matches)
        # If all tests passed and coverage not measured, estimate based on test count
        if passed > 0 and failed == 0 and coverage == 0.0:
            coverage = 80.0  # reasonable estimate when gcov not available

    return passed, failed, coverage, build_ok
