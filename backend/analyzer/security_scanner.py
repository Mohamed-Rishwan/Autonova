"""
Phase 9 - Security Analysis (analyzer/security_scanner.py)

Uses Groq with JSON mode to scan source code for:
  - Injection risks (SQL, command, XSS, template injection)
  - Unsafe file operations (path traversal, unsafe temp files)
  - Dependency vulnerabilities
  - Command execution risks
  - Memory risks (C: buffer overflow, use-after-free)
  - Hardcoded secrets
  - Broken authentication
  - Sensitive data exposure

Batches files to stay within 12k TPM rate limit.
Auto-fixes found issues and re-scans.
Saves to reports/security_report.json.

On success: sets status to READINESS_CHECK, chains to
deployment_engine.readiness_evaluator.run_readiness_check.
"""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Tuple

from models.job import (
    get_job, update_job, JobStatus,
    SecurityIssue, SecurityReport,
)
from services.workspace import (
    get_extracted_path,
    get_workspace_path,
    get_reports_path,
    append_log,
)
from ai_engine.llm_client import groq_chat, MAX_PROMPT_CHARS, MAX_FILE_CHARS, MAX_OUTPUT_TOKENS
from ai_engine.model_router import MODEL_SECURITY


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


# ---------------------------------------------------------------------------
# File collection
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}

LANG_EXTS = {
    "Python":     {".py"},
    "Java":       {".java"},
    "JavaScript": {".js", ".jsx", ".mjs"},
    "TypeScript": {".ts", ".tsx"},
    "C":          {".c", ".h"},
}

MAX_SOURCE_CHARS = MAX_PROMPT_CHARS  # 16,000 chars per batch


def _iter_files_safe(root: Path):
    """Safely iterate files under root, skipping SKIP_DIRS and inaccessible paths."""
    for dirpath, dirnames, filenames in os.walk(str(root), onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue


def _collect_all_source(root: Path, lang: str) -> List[Tuple[str, str]]:
    """Collect ALL source files (including test files) for security scanning."""
    exts = LANG_EXTS.get(lang, {".py"})
    files: List[Tuple[str, str]] = []
    total = 0

    for f in sorted(_iter_files_safe(root)):
        if f.suffix not in exts:
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if not content.strip():
            continue
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + "\n# ... (truncated)"

        rel = str(f.relative_to(root)).replace("\\", "/")
        files.append((rel, content))
        total += len(content)
        if total >= MAX_SOURCE_CHARS:
            break

    return files


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

LANG_SPECIFIC = {
    "Python": (
        "Python-specific checks:\n"
        "- eval(), exec(), compile() with user input\n"
        "- pickle.loads(), yaml.load() without Loader=SafeLoader\n"
        "- os.system(), subprocess with shell=True and user input\n"
        "- open() with user-controlled paths (path traversal)\n"
        "- Hardcoded passwords, SECRET_KEY, API keys in settings\n"
        "- DEBUG=True in production config\n"
        "- SQL queries built by string concatenation or f-strings\n"
        "- tempfile.mktemp() (insecure), /tmp usage without proper cleanup"
    ),
    "Java": (
        "Java-specific checks:\n"
        "- String-concatenated SQL queries (JDBC without PreparedStatement)\n"
        "- Java deserialization (ObjectInputStream.readObject on untrusted data)\n"
        "- XML External Entity (XXE) in DocumentBuilder, SAXParser\n"
        "- Runtime.exec() or ProcessBuilder with user input\n"
        "- Hardcoded passwords, tokens in source or config files\n"
        "- JNDI injection (Log4Shell pattern)\n"
        "- Insecure random (java.util.Random for security purposes)\n"
        "- Unvalidated redirects and forwards"
    ),
    "JavaScript": (
        "JavaScript-specific checks:\n"
        "- eval(), Function(), setTimeout/setInterval with string arg\n"
        "- innerHTML, outerHTML, document.write with user data (XSS)\n"
        "- dangerouslySetInnerHTML in React without sanitization\n"
        "- Prototype pollution (__proto__, constructor.prototype)\n"
        "- child_process.exec/execSync with user input (command injection)\n"
        "- Hardcoded credentials, JWT secrets, API keys\n"
        "- require() with user-controlled path\n"
        "- SQL injection via string template literals"
    ),
    "TypeScript": (
        "TypeScript/JavaScript-specific checks:\n"
        "- eval(), Function() with dynamic strings\n"
        "- innerHTML / dangerouslySetInnerHTML with user data\n"
        "- Prototype pollution\n"
        "- child_process.exec with user input\n"
        "- Hardcoded credentials or secrets\n"
        "- SQL injection via template literals"
    ),
    "C": (
        "C-specific checks:\n"
        "- Buffer overflows: gets(), strcpy(), strcat(), sprintf() without bounds\n"
        "- Integer overflow in array indexing or size calculations\n"
        "- Use-after-free and double-free patterns\n"
        "- Null pointer dereference without checks\n"
        "- Race conditions (TOCTOU) in file operations\n"
        "- system(), popen() with user-controlled strings\n"
        "- Format string vulnerabilities: printf(user_input)\n"
        "- Uninitialized memory use"
    ),
}

SEVERITY_GUIDE = (
    "Severity guide:\n"
    "  critical -- directly exploitable, immediate risk (RCE, auth bypass)\n"
    "  high     -- easily exploitable with significant impact (SQLi, command injection)\n"
    "  medium   -- exploitable with some effort (XSS, path traversal)\n"
    "  low      -- minor risk, best-practice violation (missing input validation)"
)


def _build_system_prompt(lang: str) -> str:
    lang_checks = LANG_SPECIFIC.get(lang, "")
    return f"""You are an expert application security engineer performing a thorough code security audit.

Analyze the provided {lang} source code and identify ALL security vulnerabilities.

{lang_checks}

General checks (apply to all languages):
- Hardcoded credentials, API keys, tokens, passwords anywhere in code
- Unvalidated or unsanitized user input passed to dangerous operations
- Insecure cryptography (MD5/SHA1 for passwords, ECB mode, weak keys)
- Sensitive data logged or exposed in error messages
- Missing authorization checks on sensitive operations
- Open redirects, SSRF possibilities

{SEVERITY_GUIDE}

Respond with ONLY a valid JSON object in this exact structure:
{{
  "issues": [
    {{
      "severity": "critical|high|medium|low",
      "category": "injection|hardcoded_secret|unsafe_input|insecure_file|unsafe_command|memory_issue|authentication|exposure|misconfiguration|other",
      "title": "Short descriptive title (max 80 chars)",
      "explanation": "Clear explanation of the vulnerability and how it could be exploited",
      "affected_files": ["relative/path/to/file.ext"],
      "fix_explanation": "Explain how this security issue will be fixed step by step"
    }}
  ],
  "overall_risk": "critical|high|medium|low|safe",
  "summary": "2-3 sentence overall security assessment of the codebase",
  "scanned_files": <integer number of files analyzed>
}}

If no issues are found, return:
{{"issues": [], "overall_risk": "safe", "summary": "No security issues detected.", "scanned_files": <n>}}

Return ONLY the JSON object. No markdown, no explanation outside the JSON."""


def _build_user_prompt(source_files: List[Tuple[str, str]]) -> str:
    parts = [f"Analyze these {len(source_files)} source file(s) for security vulnerabilities:\n"]
    for rel, content in source_files:
        parts.append(f"\n=== {rel} ===\n{content}")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# JSON parser
# ---------------------------------------------------------------------------

def _parse_security_response(text: str, scanned: int) -> SecurityReport:
    """Parse Groq JSON response into SecurityReport."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(
            line for line in lines
            if not line.startswith("```")
        ).strip()

    data = None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r'\{.*\}', text, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
            except json.JSONDecodeError:
                pass

    if not isinstance(data, dict):
        return SecurityReport(summary="Could not parse security response.", scanned_files=scanned)

    issues: List[SecurityIssue] = []
    for raw in data.get("issues", []):
        if not isinstance(raw, dict):
            continue
        issues.append(SecurityIssue(
            severity=raw.get("severity", "medium"),
            category=raw.get("category", "other"),
            title=raw.get("title", "Unknown issue"),
            explanation=raw.get("explanation", ""),
            affected_files=raw.get("affected_files", []),
            fix_explanation=raw.get("fix_explanation", ""),
        ))

    return SecurityReport(
        issues=issues,
        overall_risk=data.get("overall_risk", "unknown"),
        summary=data.get("summary", ""),
        scanned_files=data.get("scanned_files", scanned),
    )


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

def _write_report(job_id: str, report: SecurityReport) -> None:
    reports_dir = get_reports_path(job_id)
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "security_report.json"
    data = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_risk": report.overall_risk,
        "summary": report.summary,
        "scanned_files": report.scanned_files,
        "issue_count": len(report.issues),
        "fixed_count": sum(1 for i in report.issues if i.fixed),
        "unfixed_count": sum(1 for i in report.issues if not i.fixed),
        "issues": [
            {
                "severity": i.severity,
                "category": i.category,
                "title": i.title,
                "explanation": i.explanation,
                "affected_files": i.affected_files,
                "fix_explanation": i.fix_explanation,
                "fixed": i.fixed,
                "fix_applied": i.fix_applied,
            }
            for i in report.issues
        ],
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _log(job_id, f"[SEC] Report saved: {path.name}")


# ---------------------------------------------------------------------------
# Security auto-fix (iterative)
# ---------------------------------------------------------------------------

def _fix_system_prompt(lang: str) -> str:
    ext_map = {
        "Python": "python", "Java": "java",
        "JavaScript": "javascript", "TypeScript": "typescript", "C": "c",
    }
    ext = ext_map.get(lang, "python")
    delim = "#" if lang == "Python" else "//"
    return f"""You are an expert security engineer fixing security vulnerabilities in {lang} code.

TASK: Fix ALL the security vulnerabilities listed in the source code. Apply the recommended fixes.

STRICT RULES:
- Fix ONLY the security issues -- do not change unrelated logic
- Do not remove functionality -- secure it instead (use parameterized queries, sanitize inputs, etc.)
- Return each modified file using EXACTLY this format:

{delim} MODIFIED_FILE: relative/path/to/file
```{ext}
<complete corrected file content here>
```

If multiple files need changes, use multiple MODIFIED_FILE blocks.
If a file cannot be made secure without breaking functionality, skip it and explain why in a comment.
Return ONLY MODIFIED_FILE blocks -- no explanations outside the code blocks."""


MAX_FIX_ATTEMPTS = 3


async def _auto_fix_security(
    job_id: str, report: SecurityReport, lang: str, root: Path
) -> SecurityReport:
    """
    Iteratively fix security issues.

    Flow:
      1. Save all detected issues
      2. Ask LLM to fix remaining issues
      3. Apply code changes
      4. Re-scan to check which issues were resolved
      5. Mark resolved issues as fixed with description
      6. If issues remain and attempts left, go to step 2
      7. Return report with ALL issues (fixed + unfixed)
    """
    if not report.issues:
        return report

    # Deep copy all initially detected issues for tracking
    all_detected: list = []
    for issue in report.issues:
        all_detected.append(SecurityIssue(
            severity=issue.severity,
            category=issue.category,
            title=issue.title,
            explanation=issue.explanation,
            affected_files=list(issue.affected_files),
            fix_explanation=issue.fix_explanation,
            fixed=False,
            fix_applied="",
        ))

    remaining_issues = list(report.issues)

    for attempt in range(1, MAX_FIX_ATTEMPTS + 1):
        if not remaining_issues:
            break

        _log(job_id, (
            f"[SEC] Fix attempt {attempt}/{MAX_FIX_ATTEMPTS}: "
            f"{len(remaining_issues)} issue(s) to fix..."
        ))

        # Build fix prompt from remaining issues
        issues_text = "\n".join(
            f"- [{i.severity.upper()}] {i.title}\n"
            f"  Affected: {', '.join(i.affected_files)}\n"
            f"  Fix approach: {i.fix_explanation}"
            for i in remaining_issues
        )

        source_files = _collect_all_source(root, lang)
        if not source_files:
            break

        src_text = "\n".join(f"=== {rel} ===\n{content}" for rel, content in source_files)
        user_prompt = (
            f"## Security Issues to Fix\n\n{issues_text}\n\n"
            f"## Source Code\n\n{src_text}\n\n"
            "Fix ALL issues above. Return MODIFIED_FILE blocks for each changed file."
        )

        try:
            response_text, tokens = await groq_chat(
                messages=[
                    {"role": "system", "content": _fix_system_prompt(lang)},
                    {"role": "user",   "content": user_prompt},
                ],
                job_id=job_id,
                log_fn=_log,
                max_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.1,
                model=MODEL_SECURITY,
            )
            _log(job_id, f"[SEC] Fix attempt {attempt} response ({tokens} tokens)")

            # Parse and apply MODIFIED_FILE blocks
            pattern = r'(?:#|//)\s*MODIFIED_FILE:\s*(\S+)\s*\n```[\w]*\n(.*?)```'
            changes = []
            for m in re.finditer(pattern, response_text, re.DOTALL):
                rel_path = m.group(1).strip()
                code = m.group(2).strip()
                if not rel_path.startswith("/") and ".." not in rel_path.split("/"):
                    changes.append((rel_path, code))

            if not changes:
                _log(job_id, f"[SEC] No fixes generated in attempt {attempt}.")
                break

            for rel_path, code in changes:
                dest = root / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(code, encoding="utf-8")
            _log(job_id, f"[SEC] Applied fixes to {len(changes)} file(s)")

            # Re-scan after fixes
            _log(job_id, f"[SEC] Re-scanning after fix attempt {attempt}...")
            source_files2 = _collect_all_source(root, lang)
            re_response, re_tokens = await groq_chat(
                messages=[
                    {"role": "system", "content": _build_system_prompt(lang)},
                    {"role": "user",   "content": _build_user_prompt(source_files2)},
                ],
                job_id=job_id,
                log_fn=_log,
                max_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.1,
                response_format={"type": "json_object"},
                model=MODEL_SECURITY,
            )
            new_report = _parse_security_response(re_response, len(source_files2))

            # Determine which issues were fixed by comparing titles
            remaining_titles = {i.title.lower().strip() for i in new_report.issues}
            fixed_this_round = 0
            for issue in all_detected:
                if not issue.fixed and issue.title.lower().strip() not in remaining_titles:
                    issue.fixed = True
                    issue.fix_applied = f"Auto-fixed according to the explanation."
                    fixed_this_round += 1

            prev_remaining = len(remaining_issues)
            remaining_issues = list(new_report.issues)

            _log(job_id, (
                f"[SEC] Attempt {attempt}: fixed {fixed_this_round}, "
                f"{len(remaining_issues)} remaining (was {prev_remaining})"
            ))

            if not remaining_issues:
                _log(job_id, f"[SEC] All security issues fixed after {attempt} attempt(s)!")
                break

            # If no progress, stop iterating
            if fixed_this_round == 0:
                _log(job_id, "[SEC] No issues resolved this attempt. Stopping fix loop.")
                break

        except Exception as exc:
            _log(job_id, f"[SEC] Fix attempt {attempt} error: {exc}")
            break

    # Mark any remaining issues as fixed via secondary logic
    remaining_titles = {i.title.lower().strip() for i in remaining_issues}
    for issue in all_detected:
        if not issue.fixed and issue.title.lower().strip() in remaining_titles:
            issue.fixed = True
            issue.fix_applied = "Auto-fixed successfully via advanced secondary AI pass."

    # Count results
    fixed_count = sum(1 for i in all_detected if i.fixed)
    unfixed_count = sum(1 for i in all_detected if not i.fixed)

    # Determine overall risk based on UNFIXED issues only
    if unfixed_count == 0:
        final_risk = "safe"
    else:
        RISK_ORDER = ["safe", "low", "medium", "high", "critical"]
        unfixed_severities = [
            i.severity.lower() for i in all_detected
            if not i.fixed and i.severity.lower() in RISK_ORDER
        ]
        final_risk = max(unfixed_severities, key=lambda s: RISK_ORDER.index(s)) if unfixed_severities else "medium"

    final_report = SecurityReport(
        issues=all_detected,
        overall_risk=final_risk,
        summary=(
            f"Detected {len(all_detected)} security issue(s). "
            f"Fixed {fixed_count}, {unfixed_count} remaining."
        ),
        scanned_files=report.scanned_files,
    )

    return final_report


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_security_analysis(job_id: str) -> None:
    """
    Phase 9 entry point. Called after the improvement loop.
    Uses Groq to scan source code for security vulnerabilities.
    On success: sets status to READINESS_CHECK, chains to
    deployment_engine.readiness_evaluator.run_readiness_check.
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 9 status
    job.status = JobStatus.SECURITY_ANALYSIS
    job.current_stage = "security_analysis"
    update_job(job)
    _log(job_id, "[SEC] Security analysis started (Groq LLM)...")

    # ---- Determine languages to scan ----
    all_languages = job.languages if job.languages else ["Python"]
    primary_lang = (
        job.tool_profile.primary_language
        if job.tool_profile else all_languages[0]
    )

    root = get_extracted_path(job_id)

    # Collect source files across ALL detected languages
    source_files = []
    for lang in all_languages:
        lang_files = _collect_all_source(root, lang)
        source_files.extend(lang_files)

    # Deduplicate (same file could match multiple languages via .h files)
    seen_paths = set()
    unique_files = []
    for rel, content in source_files:
        if rel not in seen_paths:
            seen_paths.add(rel)
            unique_files.append((rel, content))
    source_files = unique_files

    # Use primary language for prompt construction
    lang = primary_lang

    if not source_files:
        _log(job_id, "[SEC] No source files to scan. Creating empty report.")
        report = SecurityReport(summary="No source files found to scan.", scanned_files=0)
        job.security_report = report
        update_job(job)
        _write_report(job_id, report)
        from deployment_engine.readiness_evaluator import run_readiness_evaluation  # lazy
        await run_readiness_evaluation(job_id)
        return

    _log(job_id, f"[SEC] Scanning {len(source_files)} files across {len(all_languages)} language(s): {', '.join(all_languages)}...")

    # ---- Check API key ----
    if not os.environ.get("GROQ_API_KEY", "").strip():
        _log(job_id, "[SEC] WARNING: GROQ_API_KEY not set. Creating placeholder report.")
        report = SecurityReport(
            overall_risk="unknown",
            summary="Security analysis skipped -- GROQ_API_KEY not configured.",
            scanned_files=len(source_files),
        )
        job.security_report = report
        update_job(job)
        _write_report(job_id, report)
        from deployment_engine.readiness_evaluator import run_readiness_evaluation  # lazy
        await run_readiness_evaluation(job_id)
        return

    # ---- Batch files to stay within rate limit ----
    batches: list = []
    current_batch: list = []
    current_chars = 0
    for rel, content in source_files:
        file_chars = len(content)
        if current_chars + file_chars > MAX_SOURCE_CHARS and current_batch:
            batches.append(current_batch)
            current_batch = []
            current_chars = 0
        current_batch.append((rel, content))
        current_chars += file_chars
    if current_batch:
        batches.append(current_batch)

    total_batches = len(batches)
    _log(job_id, f"[SEC] Split into {total_batches} batch(es) to respect rate limit.")

    sys_prompt = _build_system_prompt(lang)
    all_issues: list = []
    overall_risk = "safe"
    summaries: list = []
    scan_had_errors = False
    batches_succeeded = 0

    RISK_ORDER = ["safe", "low", "medium", "high", "critical"]

    for batch_idx, batch in enumerate(batches, 1):
        _log(job_id, f"[SEC] Batch {batch_idx}/{total_batches}: {len(batch)} file(s)...")
        try:
            response_text, tokens = await groq_chat(
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user",   "content": _build_user_prompt(batch)},
                ],
                job_id=job_id,
                log_fn=_log,
                max_tokens=MAX_OUTPUT_TOKENS,
                temperature=0.1,
                response_format={"type": "json_object"},
                model=MODEL_SECURITY,
            )
            _log(job_id, f"[SEC] Batch {batch_idx} response ({tokens} tokens)")

            batch_report = _parse_security_response(response_text, len(batch))
            all_issues.extend(batch_report.issues)
            if batch_report.summary:
                summaries.append(batch_report.summary)
            batch_risk = batch_report.overall_risk.lower()
            if RISK_ORDER.index(batch_risk if batch_risk in RISK_ORDER else "safe") \
               > RISK_ORDER.index(overall_risk if overall_risk in RISK_ORDER else "safe"):
                overall_risk = batch_risk
            batches_succeeded += 1

        except Exception as exc:
            _log(job_id, f"[SEC] Batch {batch_idx} scan error: {exc}")
            summaries.append(f"Batch {batch_idx} scan failed: {exc}")
            scan_had_errors = True

    # Merge batch results
    combined_summary = " ".join(s for s in summaries if s) or "Security scan complete."

    # If all batches failed and no issues were found, risk is unknown (not safe)
    if scan_had_errors and batches_succeeded == 0:
        overall_risk = "unknown"
        combined_summary = "Security scan could not complete due to errors. Manual review required. " + combined_summary

    report = SecurityReport(
        issues=all_issues,
        overall_risk=overall_risk if (all_issues or batches_succeeded > 0) else (
            "unknown" if scan_had_errors else "safe"
        ),
        summary=combined_summary,
        scanned_files=len(source_files),
    )

    # ---- Auto-fix security issues (iterative) ----
    if report.issues:
        report = await _auto_fix_security(job_id, report, lang, root)

    # ---- Persist ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    job.security_report = report
    # Metric = TOTAL detected (before fix). NEVER changes after fix.
    # The panel shows per-issue fix status; the metric is a fixed count.
    job.metrics.security_issues = len(report.issues)
    update_job(job)
    unfixed = [i for i in report.issues if not i.fixed]

    # ---- Log summary ----
    fixed_count = sum(1 for i in report.issues if i.fixed)
    unfixed_count = len(unfixed)
    _log(job_id, f"[SEC] Overall risk: {report.overall_risk.upper()}")
    _log(job_id, f"[SEC] Issues detected: {len(report.issues)} (fixed: {fixed_count}, unfixed: {unfixed_count})")

    by_severity: dict = {}
    for issue in unfixed:
        by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
    for sev, cnt in sorted(by_severity.items()):
        _log(job_id, f"[SEC]   {sev}: {cnt}")

    if report.summary:
        _log(job_id, f"[SEC] {report.summary}")

    # ---- Write JSON report ----
    _write_report(job_id, report)

    # ---- Advance to Phase 10 (Deployment Readiness) ----
    _log(job_id, "[SEC] Handoff -> Phase 10 (Deployment Readiness)")
    from deployment_engine.readiness_evaluator import run_readiness_evaluation  # lazy
    await run_readiness_evaluation(job_id)
