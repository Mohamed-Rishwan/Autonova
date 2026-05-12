"""
Phase 11 - Documentation Generation
(reporting_engine/documentation_generator.py)

Uses Kimi K2 (MODEL_DOCS) via Groq to generate:
  - Function-level docstrings for undocumented functions
  - Project overview / summary
  - Module documentation
  - Saves to reports/project_documentation.md and a docs JSON index

On success: sets status to REPORTING, chains to
reporting_engine.report_generator.run_reporting
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict

from models.job import get_job, update_job, JobStatus
from models.function import FunctionMetadata, FunctionIntent
from services.workspace import (
    get_extracted_path, get_workspace_path,
    get_reports_path, get_intent_registry_path,
    append_log,
)
from ai_engine.llm_client import groq_chat, MAX_OUTPUT_TOKENS
from ai_engine.model_router import MODEL_DOCS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


MAX_FUNCTIONS_PER_BATCH = 8
MAX_SNIPPET_CHARS = 800


def _load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _needs_documentation(fn: FunctionMetadata) -> bool:
    """True if the function lacks meaningful documentation."""
    if fn.name.startswith("_") and not fn.name.startswith("__init__"):
        return False  # private internals -- skip
    if fn.name.startswith("test_"):
        return False
    return not bool(fn.docstring and len(fn.docstring) > 20)


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _doc_format_for_lang(lang: str):
    """Return (format_description, code_fence_tag) for a language."""
    mapping = {
        "Python": ("Google-style docstrings (Args:, Returns:, Raises:, Example:)", "python"),
        "Java": ("Javadoc comments (/** ... */ with @param, @return, @throws)", "java"),
        "JavaScript": ("JSDoc comments (/** ... */ with @param, @returns, @throws)", "javascript"),
        "TypeScript": ("JSDoc comments (/** ... */ with @param, @returns, @throws)", "typescript"),
        "C": ("C-style block comments with parameter and return descriptions", "c"),
    }
    return mapping.get(lang, ("block comments with parameter descriptions", "text"))


def _build_function_doc_prompt(
    functions: List[FunctionMetadata],
    intents: Dict[str, FunctionIntent],
    lang: str,
) -> str:
    """Build prompt asking the LLM to generate docstrings for a batch of functions."""
    fmt_desc, fence = _doc_format_for_lang(lang)

    lines = [
        f"Generate {fmt_desc} for the following {lang} functions.\n",
        "For each function, write complete documentation that includes:",
        "  - A clear one-line description",
        "  - Parameter descriptions with types",
        "  - Return value description",
        "  - Exception/error conditions",
        "  - A brief usage example (where helpful)\n",
        "Return a JSON array where each element has:",
        '  "function_id": (string, exact ID provided)',
        '  "documentation": (string, the complete docstring/comment block)\n',
    ]

    for fn in functions:
        intent = intents.get(fn.function_id)
        params_str = ", ".join(
            f"{p.name}: {p.type_hint}" if p.type_hint else p.name
            for p in fn.parameters
        )
        lines.append("---")
        lines.append(f"function_id: {fn.function_id}")
        lines.append(f"name: {fn.name}({params_str})")
        if fn.return_type:
            lines.append(f"return_type: {fn.return_type}")
        if fn.class_name:
            lines.append(f"class: {fn.class_name}")
        if intent:
            lines.append(f"purpose: {intent.purpose}")
            if intent.edge_cases:
                lines.append(f"edge_cases: {', '.join(intent.edge_cases[:3])}")
        snippet = fn.source_snippet[:MAX_SNIPPET_CHARS]
        lines.append(f"source:\n```{fence}\n{snippet}\n```")
        lines.append("")

    lines.append("Return ONLY the JSON array, no markdown wrapper.")
    return "\n".join(lines)


def _build_module_doc_prompt(modules: Dict[str, List[str]], lang: str) -> str:
    """Build prompt for module-level documentation."""
    lines = [
        f"Generate concise module documentation for a {lang} project.\n",
        "For each module listed below, write a 1-2 sentence description of its purpose.\n",
        "Return a JSON object mapping module path -> description.\n",
    ]
    for mod_path, fn_names in modules.items():
        lines.append(f"- {mod_path}: contains {', '.join(fn_names[:5])}")
        if len(fn_names) > 5:
            lines.append(f"  ... and {len(fn_names) - 5} more functions")
    lines.append("\nReturn ONLY the JSON object, no markdown wrapper.")
    return "\n".join(lines)


def _build_project_summary_prompt(job) -> str:
    """Build prompt for project-level overview generation."""
    scan = job.scan_result
    langs = ", ".join(job.languages or [])
    frameworks = ", ".join(scan.frameworks[:5]) if scan and scan.frameworks else "none"
    deps_count = sum(len(v) for v in scan.dependencies.values()) if scan else 0
    build_sys = ", ".join(scan.build_systems[:3]) if scan and scan.build_systems else "none"

    return (
        f"Write a concise PROJECT OVERVIEW for a README.md.\n\n"
        f"Project details:\n"
        f"- Languages: {langs}\n"
        f"- Frameworks: {frameworks}\n"
        f"- Dependencies: {deps_count} packages\n"
        f"- Build systems: {build_sys}\n\n"
        f"Write 3-5 sentences describing what this project likely does, its architecture, "
        f"and how to get started. Be professional and concise."
    )


# ---------------------------------------------------------------------------
# Response parsers
# ---------------------------------------------------------------------------

def _parse_doc_response(text: str) -> Dict[str, str]:
    """Parse JSON array response -> {function_id: doc_string}."""
    text = text.strip()
    if text.startswith("```"):
        inner = text.splitlines()
        text = "\n".join(inner[1:-1] if inner[-1].strip() == "```" else inner[1:])

    try:
        data = json.loads(text)
        if not isinstance(data, list):
            data = [data]
        return {
            item["function_id"]: item["documentation"]
            for item in data
            if isinstance(item, dict) and "function_id" in item and "documentation" in item
        }
    except Exception:
        return {}


def _parse_module_response(text: str) -> Dict[str, str]:
    """Parse JSON object response -> {module_path: description}."""
    text = text.strip()
    if text.startswith("```"):
        inner = text.splitlines()
        text = "\n".join(inner[1:-1] if inner[-1].strip() == "```" else inner[1:])
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return {k: str(v) for k, v in data.items()}
    except Exception:
        pass
    return {}


# ---------------------------------------------------------------------------
# Documentation assembly
# ---------------------------------------------------------------------------

def _assemble_project_documentation_md(
    project_summary: str,
    module_docs: Dict[str, str],
    function_docs: Dict[str, str],
    functions: List[FunctionMetadata],
    test_docs: str = "",
    iteration_summary: str = "",
) -> str:
    """Assemble a complete project_documentation.md file."""
    sections = []

    # Header
    sections.append("# Project Documentation")
    sections.append(f"\n*Generated by Autonova on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}*\n")

    # Project overview
    if project_summary:
        sections.append("## Project Overview\n")
        sections.append(project_summary)
        sections.append("")

    # Module documentation
    if module_docs:
        sections.append("## Modules\n")
        for mod_path, description in sorted(module_docs.items()):
            sections.append(f"### `{mod_path}`\n")
            sections.append(description)
            sections.append("")

    # Function documentation
    if function_docs:
        sections.append("## Function Documentation\n")
        fn_lookup = {fn.function_id: fn for fn in functions}
        for fn_id, doc in sorted(function_docs.items()):
            fn = fn_lookup.get(fn_id)
            fn_name = fn.name if fn else fn_id.split("::")[-1]
            fn_file = fn.file_path if fn else ""
            sections.append(f"### `{fn_name}`")
            if fn_file:
                sections.append(f"*File: {fn_file}*\n")
            sections.append("```")
            sections.append(doc)
            sections.append("```\n")

    # Test documentation (CLAUDE.md Section 18)
    if test_docs:
        sections.append("## Test Documentation\n")
        sections.append(test_docs)
        sections.append("")

    # Iteration summary (CLAUDE.md Section 18)
    if iteration_summary:
        sections.append("## Improvement Iteration Summary\n")
        sections.append(iteration_summary)
        sections.append("")

    return "\n".join(sections)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_documentation_generation(job_id: str) -> None:
    """
    Phase 11 entry point.
    Generates documentation for undocumented functions, modules, and project.
    Transitions: GENERATING_DOCS -> REPORTING
    """
    job = get_job(job_id)
    if not job:
        return

    _log(job_id, f"[DOCS] Documentation generation started (model: {MODEL_DOCS})...")

    job.status = JobStatus.GENERATING_DOCS
    job.current_stage = "generating_docs"
    update_job(job)

    ws = get_workspace_path(job_id)
    reports_dir = get_reports_path(job_id)
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Also create documentation dir in workspace
    doc_dir = ws / "documentation"
    doc_dir.mkdir(parents=True, exist_ok=True)

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        _log(job_id, "[DOCS] GROQ_API_KEY not configured. Skipping documentation generation.")
        await _advance(job_id)
        return

    # ---- Load function registry and intents ----
    functions: List[FunctionMetadata] = []
    intents: Dict[str, FunctionIntent] = {}

    from services.workspace import get_metadata_registry_path
    registry_file = get_metadata_registry_path(job_id) / "functions.json"
    if registry_file.exists():
        try:
            data = json.loads(registry_file.read_text(encoding="utf-8"))
            functions = [FunctionMetadata(**f) for f in data.get("functions", [])]
        except Exception:
            pass

    intent_file = get_intent_registry_path(job_id) / "intents.json"
    if intent_file.exists():
        try:
            data = json.loads(intent_file.read_text(encoding="utf-8"))
            intents = {k: FunctionIntent(**v) for k, v in data.items()}
        except Exception:
            pass

    # ---- 1. Function-level documentation ----
    to_document = [fn for fn in functions if _needs_documentation(fn)]
    _log(job_id, f"[DOCS] {len(to_document)}/{len(functions)} functions need documentation.")

    all_function_docs: Dict[str, str] = {}

    # Group by language
    lang_groups: Dict[str, List[FunctionMetadata]] = {}
    for fn in to_document:
        lang_groups.setdefault(fn.language, []).append(fn)

    for lang, lang_fns in lang_groups.items():
        for batch_start in range(0, len(lang_fns), MAX_FUNCTIONS_PER_BATCH):
            job = get_job(job_id)
            if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
                return

            batch = lang_fns[batch_start:batch_start + MAX_FUNCTIONS_PER_BATCH]
            prompt = _build_function_doc_prompt(batch, intents, lang)

            try:
                response, tokens = await groq_chat(
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a technical writer generating precise, helpful code "
                                "documentation. Return valid JSON only."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    job_id=job_id,
                    log_fn=_log,
                    max_tokens=MAX_OUTPUT_TOKENS,
                    temperature=0.2,
                    model=MODEL_DOCS,
                )

                batch_docs = _parse_doc_response(response)
                all_function_docs.update(batch_docs)

                batch_num = batch_start // MAX_FUNCTIONS_PER_BATCH + 1
                _log(job_id, (
                    f"[DOCS] {lang} batch {batch_num}: "
                    f"{len(batch_docs)}/{len(batch)} docs generated ({tokens} tokens)"
                ))

            except Exception as exc:
                _log(job_id, f"[DOCS] Batch error ({lang}): {exc}. Continuing...")

    # ---- 2. Module-level documentation ----
    module_docs: Dict[str, str] = {}
    modules: Dict[str, List[str]] = {}
    for fn in functions:
        modules.setdefault(fn.file_path, []).append(fn.name)

    if modules:
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            primary_lang = job.languages[0] if job.languages else "Python"
            prompt = _build_module_doc_prompt(modules, primary_lang)
            try:
                response, tokens = await groq_chat(
                    messages=[
                        {"role": "system", "content": "You write concise technical module descriptions. Return valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    job_id=job_id,
                    log_fn=_log,
                    max_tokens=1000,
                    temperature=0.2,
                    model=MODEL_DOCS,
                )
                module_docs = _parse_module_response(response)
                _log(job_id, f"[DOCS] Module docs generated for {len(module_docs)} modules ({tokens} tokens).")
            except Exception as exc:
                _log(job_id, f"[DOCS] Module doc error: {exc}. Continuing...")

    # ---- 3. Project overview / summary ----
    project_summary = ""
    job = get_job(job_id)
    if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
        prompt = _build_project_summary_prompt(job)
        try:
            response, tokens = await groq_chat(
                messages=[
                    {"role": "system", "content": "You write clear, concise technical documentation."},
                    {"role": "user", "content": prompt},
                ],
                job_id=job_id,
                log_fn=_log,
                max_tokens=500,
                temperature=0.3,
                model=MODEL_DOCS,
            )
            project_summary = response.strip()
            _log(job_id, f"[DOCS] Project summary generated ({tokens} tokens).")
        except Exception as exc:
            _log(job_id, f"[DOCS] Project summary error: {exc}. Continuing...")

    # ---- 4. Test documentation (CLAUDE.md Section 18) ----
    test_docs = ""
    from services.workspace import get_generated_tests_path, get_execution_results_path
    gen_tests_dir = get_generated_tests_path(job_id)
    exec_results_dir = get_execution_results_path(job_id)

    test_files_list = list(gen_tests_dir.glob("*")) if gen_tests_dir.exists() else []
    test_report_file = exec_results_dir / "test_report.json" if exec_results_dir.exists() else None

    if test_files_list or (test_report_file and test_report_file.exists()):
        test_doc_parts = []
        # List generated test files
        if test_files_list:
            test_doc_parts.append(f"**Generated Test Files:** {len(test_files_list)}\n")
            for tf in sorted(test_files_list):
                if tf.is_file():
                    test_doc_parts.append(f"- `{tf.name}`")

        # Include test execution results
        if test_report_file and test_report_file.exists():
            try:
                tr = json.loads(test_report_file.read_text(encoding="utf-8"))
                test_doc_parts.append(f"\n**Test Execution Results:**")
                test_doc_parts.append(f"- Framework: {tr.get('framework', 'unknown')}")
                test_doc_parts.append(f"- Total tests: {tr.get('total', 0)}")
                test_doc_parts.append(f"- Passed: {tr.get('passed', 0)}")
                test_doc_parts.append(f"- Failed: {tr.get('failed', 0)}")
                test_doc_parts.append(f"- Pass rate: {tr.get('pass_rate', 0)}%")
            except Exception:
                pass

        # Coverage info
        cov_file = exec_results_dir / "coverage_report.json"
        if cov_file.exists():
            try:
                cr = json.loads(cov_file.read_text(encoding="utf-8"))
                test_doc_parts.append(f"- Coverage: {cr.get('coverage_pct', 0)}%")
                test_doc_parts.append(f"- Target: {cr.get('target_pct', 95)}%")
                test_doc_parts.append(f"- Meets target: {'Yes' if cr.get('meets_target') else 'No'}")
            except Exception:
                pass

        test_docs = "\n".join(test_doc_parts)
        _log(job_id, f"[DOCS] Test documentation generated ({len(test_files_list)} test files documented).")

    # ---- 5. Iteration summary (CLAUDE.md Section 18) ----
    iteration_summary = ""
    from services.workspace import get_iterations_path
    itr_dir = get_iterations_path(job_id)
    if itr_dir.exists():
        itr_files = sorted(itr_dir.glob("iteration_*.json"))
        if itr_files:
            itr_parts = [f"**Total Iterations:** {len(itr_files)}\n"]
            itr_parts.append("| Iteration | Passed | Failed | Coverage | Pass Rate | Improvement |")
            itr_parts.append("|-----------|--------|--------|----------|-----------|-------------|")
            for itr_file in itr_files:
                try:
                    itr = json.loads(itr_file.read_text(encoding="utf-8"))
                    itr_parts.append(
                        f"| {itr.get('iteration', '?')} "
                        f"| {itr.get('passed', 0)} "
                        f"| {itr.get('failed', 0)} "
                        f"| {itr.get('coverage', 0):.1f}% "
                        f"| {itr.get('pass_rate', 0):.1f}% "
                        f"| {itr.get('improvement_pct', 0):.1f}% |"
                    )
                except Exception:
                    pass

            # Final status
            job = get_job(job_id)
            if job:
                itr_parts.append(
                    f"\n**Final Metrics:** Coverage={job.metrics.coverage:.1f}%, "
                    f"Pass Rate={job.metrics.pass_rate:.1f}%, "
                    f"Failure Rate={job.metrics.failure_rate:.1f}%"
                )
            iteration_summary = "\n".join(itr_parts)
            _log(job_id, f"[DOCS] Iteration summary generated ({len(itr_files)} iterations).")

    # ---- Save outputs ----

    # 1. Function docs JSON index -> documentation/function_docs.json
    func_docs_file = doc_dir / "function_docs.json"
    func_docs_file.write_text(
        json.dumps(all_function_docs, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 2. Module docs JSON -> documentation/module_docs.json
    if module_docs:
        module_docs_file = doc_dir / "module_docs.json"
        module_docs_file.write_text(
            json.dumps(module_docs, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # 3. Project summary -> documentation/project_summary.md
    if project_summary:
        (doc_dir / "project_summary.md").write_text(project_summary, encoding="utf-8")

    # 4. Assembled project_documentation.md -> reports/project_documentation.md
    full_md = _assemble_project_documentation_md(
        project_summary, module_docs, all_function_docs, functions,
        test_docs=test_docs, iteration_summary=iteration_summary,
    )
    (reports_dir / "project_documentation.md").write_text(full_md, encoding="utf-8")

    # 5. Docs index JSON -> reports/docs_index.json
    docs_index = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "job_id": job_id,
        "model": MODEL_DOCS,
        "function_docs_count": len(all_function_docs),
        "module_docs_count": len(module_docs),
        "has_project_summary": bool(project_summary),
        "has_test_docs": bool(test_docs),
        "has_iteration_summary": bool(iteration_summary),
        "files": {
            "function_docs": "documentation/function_docs.json",
            "module_docs": "documentation/module_docs.json" if module_docs else None,
            "project_summary": "documentation/project_summary.md" if project_summary else None,
            "full_documentation": "reports/project_documentation.md",
        },
    }
    (reports_dir / "docs_index.json").write_text(
        json.dumps(docs_index, indent=2), encoding="utf-8",
    )

    _log(job_id, (
        f"[DOCS] Documentation generation complete. "
        f"{len(all_function_docs)} functions, {len(module_docs)} modules documented."
    ))

    # Refresh the Documentation Completeness score in the Phase 10 readiness report
    # now that project_documentation.md has been written.
    try:
        from deployment_engine.readiness_evaluator import refresh_documentation_score
        refresh_documentation_score(job_id)
    except Exception:
        pass

    await _advance(job_id)


async def _advance(job_id: str) -> None:
    """Chain to Phase 12 (report generator)."""
    job = get_job(job_id)
    if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
        _log(job_id, "[DOCS] Handoff -> Phase 12 (Final Report)")
        from reporting_engine.report_generator import run_reporting  # lazy
        await run_reporting(job_id)
