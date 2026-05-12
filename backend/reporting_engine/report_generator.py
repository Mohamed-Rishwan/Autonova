"""
Phase 12 - Final Report Generator
(reporting_engine/report_generator.py)

Generates final reports:
  - Assembles final_project/ directory with improved source, tests, reports, logs
  - Generates PDF report (fpdf2) with cover page, metrics, improvement history,
    security, readiness, function intelligence, recommendations
  - Creates reports/final_report.json
  - On success: sets status to PACKAGING, chains to services.package_artifacts

Transitions: REPORTING -> PACKAGING
"""

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any

from models.job import get_job, update_job, JobStatus
from services.workspace import (
    get_extracted_path, get_workspace_path,
    get_reports_path, get_final_path,
    get_iterations_path, append_log,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Final project assembly
# ---------------------------------------------------------------------------

def _assemble_final_project(
    extracted: Path, ws: Path, final_dir: Path, job,
) -> None:
    """Copy improved source, tests, reports, logs, and registries into final_project/."""
    final_dir.mkdir(parents=True, exist_ok=True)

    # improved_source_code/ -- full copy of extracted_project (with improvements)
    src_dest = final_dir / "improved_source_code"
    if src_dest.exists():
        shutil.rmtree(str(src_dest))
    if extracted.exists():
        shutil.copytree(str(extracted), str(src_dest))

    # generated_tests/ -- AI-generated test files only
    if job.generated_test_files:
        gen_dest = final_dir / "generated_tests"
        gen_dest.mkdir(exist_ok=True)
        for rel_path in job.generated_test_files:
            src = extracted / rel_path
            if src.exists():
                dest_file = gen_dest / Path(rel_path).name
                shutil.copy2(str(src), str(dest_file))

    # reports/ -- all JSON reports (PDF added later)
    reports_src = ws / "reports"
    reports_dest = final_dir / "reports"
    if reports_src.exists():
        if reports_dest.exists():
            shutil.rmtree(str(reports_dest))
        shutil.copytree(str(reports_src), str(reports_dest))
    else:
        reports_dest.mkdir(exist_ok=True)

    # logs/ -- pipeline log
    logs_src = ws / "logs"
    logs_dest = final_dir / "logs"
    if logs_src.exists():
        if logs_dest.exists():
            shutil.rmtree(str(logs_dest))
        shutil.copytree(str(logs_src), str(logs_dest))

    # function_intelligence/ -- AST + intent + behavior + mismatch exports
    fi_dest = final_dir / "function_intelligence"
    fi_dest.mkdir(exist_ok=True)
    for sub in ("function_registry", "intent_registry", "actual_behavior_registry"):
        src = ws / sub
        if src.exists():
            dest = fi_dest / sub
            if dest.exists():
                shutil.rmtree(str(dest))
            shutil.copytree(str(src), str(dest))

    # documentation/ -- generated docs
    doc_src = ws / "documentation"
    if doc_src.exists():
        doc_dest = final_dir / "documentation"
        if doc_dest.exists():
            shutil.rmtree(str(doc_dest))
        shutil.copytree(str(doc_src), str(doc_dest))


# ---------------------------------------------------------------------------
# final_report.json generation
# ---------------------------------------------------------------------------

def _build_final_report_json(job_id: str, job, ws: Path) -> dict:
    """Assemble the final_report.json data structure."""
    m = job.metrics
    reports_dir = ws / "reports"

    # Load sub-reports
    sec_data = _load_json(reports_dir / "security_report.json")
    rdy_data = _load_json(reports_dir / "deployment_readiness.json")
    if not rdy_data:
        rdy_data = _load_json(reports_dir / "readiness_report.json")
    mismatch_data = _load_json(reports_dir / "mismatch_report.json")

    # Load iteration history
    itr_dir = get_iterations_path(job_id)
    iterations = []
    if itr_dir.exists():
        for f in sorted(itr_dir.glob("iteration_*.json")):
            iterations.append(_load_json(f))

    return {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_type": job.input_type,
        "input_name": job.input_name,
        "languages": job.languages,
        "coverage_report": {
            "coverage": m.coverage,
            "total_tests": m.total_tests,
            "passed_tests": m.passed_tests,
            "failed_tests": m.failed_tests,
            "pass_rate": m.pass_rate,
            "failure_rate": m.failure_rate,
        },
        "failure_analysis": {
            "failure_rate": m.failure_rate,
            "failed_tests": m.failed_tests,
            "iterations_run": m.iteration,
        },
        "security_summary": {
            "overall_risk": sec_data.get("overall_risk", "unknown"),
            "issue_count": len(sec_data.get("issues", [])),
            "summary": sec_data.get("summary", ""),
        },
        "improvement_history": {
            "total_iterations": m.iteration,
            "improvement_pct": m.improvement_pct,
            "functions_improved": m.functions_improved,
            "iterations": iterations,
        },
        "deployment_score": {
            "overall_score": rdy_data.get("overall_score", 0),
            "verdict": rdy_data.get("verdict", "unknown"),
            "summary": rdy_data.get("summary", ""),
            "checks": rdy_data.get("checks", []),
        },
        "function_intelligence": {
            "functions_extracted": m.function_count,
            "intents_generated": m.intent_count,
            "behaviors_analyzed": m.behavior_count,
            "mismatches_detected": m.mismatch_count,
            "mismatch_details": mismatch_data.get("comparisons", []),
        },
    }


# ---------------------------------------------------------------------------
# PDF report generation (fpdf2)
# ---------------------------------------------------------------------------

_C_PRIMARY = (99, 102, 241)    # indigo-500
_C_SUCCESS = (34, 197, 94)     # green-500
_C_DANGER = (239, 68, 68)      # red-500
_C_WARNING = (234, 179, 8)     # yellow-500
_C_DARK = (17, 24, 39)         # gray-900
_C_MID = (75, 85, 99)          # gray-600
_C_LIGHT = (243, 244, 246)     # gray-100
_C_WHITE = (255, 255, 255)


def _safe(text: str, maxlen: int = 0) -> str:
    """Sanitize text for fpdf2 Helvetica (Latin-1 only).

    Replaces characters outside Latin-1 with ASCII substitutes so the PDF
    renderer never raises a character-encoding error.
    """
    if not isinstance(text, str):
        text = str(text)
    # Replace common Unicode punctuation with ASCII equivalents
    replacements = {
        "\u2014": "--", "\u2013": "-", "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"', "\u2022": "*", "\u2026": "...",
        "\u00e2\u0080\u0099": "'",  # UTF-8 mojibake for right single quote
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    # Drop any remaining non-Latin-1 characters
    text = text.encode("latin-1", errors="replace").decode("latin-1")
    if maxlen and len(text) > maxlen:
        text = text[:maxlen - 1] + "…".encode("latin-1", errors="replace").decode("latin-1")
        text = text[:maxlen]
    return text


def _severity_color(sev: str) -> tuple:
    return {
        "critical": _C_DANGER,
        "high": (249, 115, 22),
        "medium": _C_WARNING,
        "low": (96, 165, 250),
    }.get(sev.lower(), _C_MID)


def _verdict_color(verdict: str) -> tuple:
    return {
        "ready": _C_SUCCESS,
        "conditional": _C_WARNING,
        "not_ready": _C_DANGER,
    }.get(verdict.lower(), _C_MID)


def _check_page_break(pdf, required_height: float) -> None:
    # 297mm is A4 height. If we pass the bottom margin, break cleanly.
    if pdf.get_y() + required_height > 297 - pdf.b_margin:
        pdf.add_page()

def _section_title(pdf, title: str) -> None:
    pdf.ln(4)
    _check_page_break(pdf, 15)  # Prevent orphaned headers
    pdf.set_fill_color(*_C_PRIMARY)
    pdf.set_text_color(*_C_WHITE)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 7, f"  {title}", fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)


def _kv_table(pdf, rows: list) -> None:
    pdf.set_font("Helvetica", "", 9)
    for i, (k, v) in enumerate(rows):
        fill = i % 2 == 0
        if fill:
            pdf.set_fill_color(*_C_LIGHT)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(55, 6, f"  {_safe(k)}", fill=fill, new_x="RIGHT", new_y="TOP", border=0)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(125, 6, _safe(str(v)), fill=fill, new_x="LMARGIN", new_y="NEXT", border=0)
    pdf.ln(2)


def _table_header(pdf, headers: list, widths: list) -> None:
    _check_page_break(pdf, 10)
    pdf.set_fill_color(*_C_DARK)
    pdf.set_text_color(*_C_WHITE)
    pdf.set_font("Helvetica", "B", 8)
    for h, w in zip(headers, widths):
        pdf.cell(w, 6, f" {h}", fill=True, border=0)
    pdf.ln()
    pdf.set_text_color(0, 0, 0)


def _table_row(pdf, cells: list, widths: list, row_color: tuple = None) -> None:
    _check_page_break(pdf, 6)
    if row_color:
        r, g, b = row_color[:3]
        pdf.set_fill_color(r, g, b)
        fill = True
    else:
        fill = False
    pdf.set_font("Helvetica", "", 8)
    for c, w in zip(cells, widths):
        pdf.cell(w, 5, f" {_safe(str(c))[:w // 2]}", fill=fill, border=0)
    pdf.ln()


def _build_recommendations(job, sec_data: dict, rdy_data: dict, m) -> list:
    """Generate actionable recommendations based on analysis results."""
    recs = []

    if m.coverage < 80:
        recs.append(
            f"Increase code coverage from {m.coverage:.1f}% to at least 80%. "
            "Add tests for uncovered branches and edge cases."
        )
    if m.failure_rate > 10:
        recs.append(
            f"Reduce the test failure rate from {m.failure_rate:.1f}%. "
            "Investigate failing tests and fix underlying logic errors."
        )

    issues = sec_data.get("issues", [])
    critical = [i for i in issues if i.get("severity") == "critical"]
    high = [i for i in issues if i.get("severity") == "high"]
    if critical:
        recs.append(
            f"Fix {len(critical)} critical security issue(s) immediately before deployment. "
            f"Critical findings: {', '.join(i['title'] for i in critical[:2])}."
        )
    if high:
        recs.append(
            f"Address {len(high)} high-severity security issue(s) prior to release."
        )

    failed_checks = [c["name"] for c in rdy_data.get("checks", []) if not c.get("passed")]
    for name in failed_checks:
        if name in ("Build Success", "Code Quality / Build"):
            recs.append("Fix the build failure. Ensure all dependencies are installed and the project compiles successfully.")
        elif "Documentation" in name:
            recs.append("Add a README.md to the project root with setup, usage, and deployment instructions.")

    if m.mismatch_count > 0:
        recs.append(
            f"Review {m.mismatch_count} intent vs behavior mismatch(es). "
            "These may indicate logic bugs where code does not match developer intent."
        )

    if not recs:
        recs.append("Project meets all quality thresholds. Proceed with standard deployment procedures.")
        recs.append("Consider setting up CI/CD pipelines to continuously monitor test coverage and security.")

    return recs


def _generate_pdf(job_id: str, ws: Path, job) -> Path:
    """Generate a professional PDF report using fpdf2."""
    try:
        from fpdf import FPDF
    except ImportError:
        _log(job_id, "[REPORT] fpdf2 not installed -- skipping PDF generation.")
        return None

    reports_dir = ws / "reports"
    pdf_path = reports_dir / "final_report.pdf"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Load JSON reports
    sec_data = _load_json(reports_dir / "security_report.json")
    rdy_data = _load_json(reports_dir / "deployment_readiness.json")
    if not rdy_data:
        rdy_data = _load_json(reports_dir / "readiness_report.json")
    itr_dir = get_iterations_path(job_id)
    iterations = []
    if itr_dir.exists():
        for f in sorted(itr_dir.glob("iteration_*.json")):
            iterations.append(_load_json(f))

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    m = job.metrics

    class PDF(FPDF):
        def header(self):
            # Save current Y (usually the top margin, e.g. 18)
            y_before = self.get_y()
            self.set_fill_color(*_C_PRIMARY)
            self.rect(0, 0, 210, 12, "F")
            self.set_font("Helvetica", "B", 9)
            self.set_text_color(*_C_WHITE)
            self.set_y(3)
            self.cell(0, 6, "AUTONOVA  --  Automated Code Quality Report", align="C")
            self.set_text_color(0, 0, 0)
            # Restore Y so body text doesn't overlap header
            self.set_y(18)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "", 7)
            self.set_text_color(*_C_MID)
            self.cell(
                0, 5,
                f"Generated {now_str}   |   Job {job_id[:8]}   |   Page {self.page_no()}",
                align="C",
            )
            self.set_text_color(0, 0, 0)

    pdf = PDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(15, 18, 15)

    # ------------------------------------------------------------------
    # PAGE 1 -- Cover / Executive Summary
    # ------------------------------------------------------------------
    pdf.add_page()
    pdf.ln(8)

    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(*_C_PRIMARY)
    pdf.cell(0, 12, "AUTONOVA", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 13)
    pdf.set_text_color(*_C_MID)
    pdf.cell(0, 8, "Automated Code Quality & Security Report", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Meta strip
    pdf.set_fill_color(*_C_LIGHT)
    pdf.set_draw_color(*_C_LIGHT)
    pdf.rect(15, pdf.get_y(), 180, 18, "F")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*_C_MID)
    pdf.set_x(15)
    langs = _safe(", ".join(job.languages) if job.languages else "-")
    pdf.cell(60, 6, f"Job ID: {job_id[:16]}...", new_x="RIGHT", new_y="TOP")
    pdf.cell(60, 6, f"Generated: {now_str}", new_x="RIGHT", new_y="TOP")
    pdf.cell(60, 6, _safe(f"Input: {job.input_type.upper()}  --  {job.input_name[:30]}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(15)
    pdf.cell(180, 6, f"Languages: {langs}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)

    # Key metric boxes (2 rows x 4 cols)
    def _metric_box(x, y, label, value, unit, color):
        pdf.set_xy(x, y)
        pdf.set_fill_color(*color)
        pdf.rect(x, y, 42, 22, "F")
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(*_C_WHITE)
        pdf.set_xy(x + 1, y + 2)
        pdf.cell(40, 5, label.upper())
        pdf.set_font("Helvetica", "B", 15)
        pdf.set_xy(x + 1, y + 8)
        pdf.cell(40, 8, f"{value}{unit}")
        pdf.set_text_color(0, 0, 0)

    row1_y = pdf.get_y()
    _metric_box(15, row1_y, "Code Coverage", f"{m.coverage:.1f}", "%", _C_SUCCESS)
    _metric_box(59, row1_y, "Pass Rate", f"{m.pass_rate:.1f}", "%", _C_PRIMARY)
    _metric_box(103, row1_y, "Failure Rate", f"{m.failure_rate:.1f}", "%", _C_DANGER)
    _metric_box(147, row1_y, "Improvement", f"{m.improvement_pct:.1f}", "%", (139, 92, 246))
    pdf.ln(28)
    row2_y = pdf.get_y()
    _metric_box(15, row2_y, "Security Issues", str(m.security_issues), "", _C_WARNING)
    _metric_box(59, row2_y, "Readiness Score", f"{m.readiness_score:.1f}", "%",
                _verdict_color(rdy_data.get("verdict", "unknown")))
    _metric_box(103, row2_y, "Iterations", str(m.iteration), "", _C_MID)
    _metric_box(147, row2_y, "Total Tests", str(m.total_tests), "", _C_MID)
    pdf.ln(28)
    row3_y = pdf.get_y()
    _metric_box(15, row3_y, "Fns Detected", str(m.function_count), "", _C_PRIMARY)
    _metric_box(59, row3_y, "Fns Tested", str(m.function_test_count), "", _C_SUCCESS)
    _metric_box(103, row3_y, "Intents Gen", str(m.intent_count), "", (139, 92, 246))
    _metric_box(147, row3_y, "Mismatches", str(m.mismatch_count), "", _C_WARNING if m.mismatch_count > 0 else _C_SUCCESS)
    pdf.ln(30)

    # ------------------------------------------------------------------
    # SECTION 1 -- Project Overview
    # ------------------------------------------------------------------
    _section_title(pdf, "1. Project Overview")
    rows = [
        ("Input Type", job.input_type.capitalize()),
        ("Input Name", job.input_name[:60] if job.input_name else "-"),
        ("Languages", langs),
    ]
    if job.scan_result:
        sr = job.scan_result
        rows.append(("Frameworks", ", ".join(sr.frameworks[:6]) or "-"))
        rows.append(("Build Systems", ", ".join(sr.build_systems[:4]) or "-"))
        rows.append(("File Count", str(sr.file_count)))
        dep_count = sum(len(v) for v in sr.dependencies.values())
        rows.append(("Dependencies", f"{dep_count} packages"))
    if job.tool_profile:
        rows.append(("Docker Image", job.tool_profile.docker_image))
    rows.append(("Build Success", "Yes" if m.build_success else "No"))
    _kv_table(pdf, rows)

    # ------------------------------------------------------------------
    # SECTION 2 -- Test Metrics
    # ------------------------------------------------------------------
    _section_title(pdf, "2. Test Metrics (Final)")
    _kv_table(pdf, [
        ("Total Tests", str(m.total_tests)),
        ("Passed Tests", str(m.passed_tests)),
        ("Failed Tests", str(m.failed_tests)),
        ("Pass Rate", f"{m.pass_rate:.2f}%"),
        ("Failure Rate", f"{m.failure_rate:.2f}%"),
        ("Code Coverage", f"{m.coverage:.2f}%"),
        ("Improvement", f"{m.improvement_pct:.2f}%"),
        ("Iterations Run", str(m.iteration)),
    ])

    # ------------------------------------------------------------------
    # SECTION 3 -- Improvement Loop History
    # ------------------------------------------------------------------
    if iterations:
        _section_title(pdf, "3. Improvement Loop History")
        headers = ["Iter", "Passed", "Failed", "Coverage", "Pass Rate", "Improvement"]
        widths = [20, 25, 25, 35, 35, 40]
        _table_header(pdf, headers, widths)
        for it in iterations:
            imp = it.get("improvement_pct", 0)
            _table_row(pdf, [
                f"#{it.get('iteration', '?')}",
                str(it.get("passed", 0)),
                str(it.get("failed", 0)),
                f"{it.get('coverage', 0):.1f}%",
                f"{it.get('pass_rate', 0):.1f}%",
                f"+{imp:.1f}%" if imp is not None else "-",
            ], widths)

    # ------------------------------------------------------------------
    # SECTION 4 -- Security Analysis
    # ------------------------------------------------------------------
    _section_title(pdf, "4. Security Analysis")
    if sec_data:
        risk = sec_data.get("overall_risk", "unknown").upper()
        rc = _severity_color(sec_data.get("overall_risk", "low"))
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*rc)
        pdf.cell(0, 6, f"Overall Risk: {risk}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, _safe(sec_data.get("summary", "")), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        issues = sec_data.get("issues", [])
        if issues:
            headers = ["Severity", "Category", "Title"]
            widths = [25, 30, 125]
            _table_header(pdf, headers, widths)
            for iss in issues:
                sev = iss.get("severity", "low")
                _table_row(pdf, [
                    sev.upper(),
                    iss.get("category", "other"),
                    iss.get("title", "")[:60],
                ], widths, row_color=(*_severity_color(sev), 30))
        else:
            pdf.set_font("Helvetica", "I", 9)
            pdf.set_text_color(*_C_SUCCESS)
            pdf.cell(0, 6, "No security issues detected.", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)
    else:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "Security analysis was not performed.", new_x="LMARGIN", new_y="NEXT")

    # ------------------------------------------------------------------
    # SECTION 5 -- Deployment Readiness
    # ------------------------------------------------------------------
    _section_title(pdf, "5. Deployment Readiness")
    if rdy_data:
        score = rdy_data.get("overall_score", 0)
        verdict = rdy_data.get("verdict", "unknown")
        vc = _verdict_color(verdict)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*vc)
        pdf.cell(0, 6, f"Score: {score:.1f}%  --  {verdict.upper().replace('_', ' ')}",
                 new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, _safe(rdy_data.get("summary", "")), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        checks = rdy_data.get("checks", [])
        if checks:
            headers = ["Check", "Result", "Score", "Detail"]
            widths = [45, 18, 18, 99]
            _table_header(pdf, headers, widths)
            for ch in checks:
                passed = ch.get("passed", False)
                rc2 = (*(_C_SUCCESS if passed else _C_DANGER), 25)
                _table_row(pdf, [
                    ch.get("name", ""),
                    "PASS" if passed else "FAIL",
                    f"{ch.get('score', 0):.0f}/100",
                    ch.get("detail", "")[:70],
                ], widths, row_color=rc2)
    else:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "Readiness check was not performed.", new_x="LMARGIN", new_y="NEXT")

    # ------------------------------------------------------------------
    # SECTION 6 -- Function Intelligence
    # ------------------------------------------------------------------
    _section_title(pdf, "6. Function Intelligence")
    fn_metrics = [
        ("Functions Extracted", str(m.function_count)),
        ("Intents Generated", str(m.intent_count)),
        ("Behaviors Analyzed", str(m.behavior_count)),
        ("Mismatches Detected", str(m.mismatch_count)),
        ("Test Functions Generated", str(m.function_test_count)),
    ]
    _kv_table(pdf, fn_metrics)

    # Mismatch details
    mismatch_file = ws / "reports" / "mismatch_report.json"
    mismatch_data = _load_json(mismatch_file)
    mismatches = [c for c in mismatch_data.get("comparisons", []) if c.get("has_mismatch")]
    if mismatches:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(0, 5, "Intent vs Behavior Mismatches:", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        headers = ["Function", "Severity", "Type", "Description"]
        widths = [50, 20, 30, 80]
        _table_header(pdf, headers, widths)
        for c in mismatches[:15]:
            fn_name = c.get("function_id", "").split("::")[-1][:20]
            sev = c.get("severity", "low")
            _table_row(pdf, [
                fn_name,
                sev.upper(),
                c.get("mismatch_type", "")[:15],
                c.get("explanation", c.get("mismatch_description", ""))[:40],
            ], widths, row_color=(*_severity_color(sev), 25))
    else:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(*_C_SUCCESS)
        pdf.cell(0, 6, "No intent vs behavior mismatches detected.", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)

    # ------------------------------------------------------------------
    # SECTION 7 -- Recommendations
    # ------------------------------------------------------------------
    _section_title(pdf, "7. Recommendations")
    recs = _build_recommendations(job, sec_data, rdy_data, m)
    pdf.set_font("Helvetica", "", 9)
    for i, rec in enumerate(recs, 1):
        pdf.set_x(15)
        pdf.multi_cell(0, 5, _safe(f"{i}. {rec}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    pdf.output(str(pdf_path))
    return pdf_path


# ---------------------------------------------------------------------------
# Async orchestrator
# ---------------------------------------------------------------------------

async def run_reporting(job_id: str) -> None:
    """
    Phase 12 entry point. Called after documentation generation.
    Assembles final_project/, generates PDF and JSON reports.
    Transitions: REPORTING -> PACKAGING
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 12 status
    job.status = JobStatus.REPORTING
    job.current_stage = "reporting"
    update_job(job)
    _log(job_id, "[REPORT] Final report generation started...")

    ws = get_workspace_path(job_id)
    extracted = get_extracted_path(job_id)
    final_dir = get_final_path(job_id)
    reports_dir = get_reports_path(job_id)

    # ---- Assemble final_project/ ----
    try:
        _assemble_final_project(extracted, ws, final_dir, job)
        _log(job_id, f"[REPORT] Final project assembled: {final_dir.name}/")
    except Exception as exc:
        _log(job_id, f"[REPORT] Assembly error: {exc}")

    # ---- Generate final_report.json ----
    try:
        report_data = _build_final_report_json(job_id, job, ws)
        report_json_path = reports_dir / "final_report.json"
        report_json_path.write_text(
            json.dumps(report_data, indent=2, default=str), encoding="utf-8",
        )
        _log(job_id, "[REPORT] final_report.json generated.")

        # Also copy into final_project/reports/
        dest_json = final_dir / "reports" / "final_report.json"
        dest_json.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(report_json_path), str(dest_json))
    except Exception as exc:
        _log(job_id, f"[REPORT] JSON report error: {exc}")

    # ---- Generate PDF ----
    try:
        pdf_path = _generate_pdf(job_id, ws, job)
        if pdf_path and pdf_path.exists():
            _log(job_id, f"[REPORT] PDF report generated: {pdf_path.name}")
            # Copy PDF into final_project/reports/
            dest_pdf = final_dir / "reports" / pdf_path.name
            dest_pdf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(pdf_path), str(dest_pdf))
    except Exception as exc:
        _log(job_id, f"[REPORT] PDF error: {exc}")

    # ---- Advance to Phase 13 (Artifact Packaging) ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    _log(job_id, "[REPORT] Handoff -> Phase 13 (Artifact Packaging)")
    from services.package_artifacts import package_artifacts  # lazy
    await package_artifacts(job_id)
