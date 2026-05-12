"""
Phase 2 - Code Analysis (Main Orchestrator)

Performs structural analysis of all source files:
  - Detects languages via language_detector
  - Parses AST for each file to extract functions and classes
  - Uses Python `ast` module for .py files, regex for Java/JS/C
  - Extracts FunctionMetadata for each function
  - Computes complexity (line counts per function)
  - Runs static analysis via static_analyzer
  - Saves results to metadata_registry/

On success, sets status to INTENT_GENERATED and chains to Phase 3
(intent_engine.intent_generator.run_intent_generation).
"""

import ast
import asyncio
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from models.job import get_job, update_job, JobStatus, ScanResult
from models.function import (
    FunctionMetadata, FunctionParameter, FunctionRegistry,
)
from services.workspace import (
    get_extracted_path,
    get_metadata_registry_path,
    get_ast_cache_path,
    append_log,
)
from analyzer.language_detector import detect_languages
from analyzer.static_analyzer import run_static_analysis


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


SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}

MAX_SNIPPET_CHARS = 2_000


def _iter_files_safe(root: Path):
    """
    Safely iterate files under root skipping SKIP_DIRS.
    Uses os.walk with onerror=lambda e: None to silently skip
    inaccessible directories (e.g. Windows junction points, WinError 1920).
    """
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue

LANG_EXT_MAP: Dict[str, str] = {
    ".py":   "Python",
    ".java": "Java",
    ".js":   "JavaScript",
    ".jsx":  "JavaScript",
    ".mjs":  "JavaScript",
    ".ts":   "TypeScript",
    ".tsx":  "TypeScript",
    ".c":    "C",
    ".h":    "C",
}


def _function_id(file_path: str, name: str, class_name: str = "") -> str:
    prefix = f"{class_name}." if class_name else ""
    return f"{file_path}::{prefix}{name}"


# ---------------------------------------------------------------------------
# Python extraction via built-in ast module
# ---------------------------------------------------------------------------

def _extract_python_functions(content: str, rel: str) -> List[FunctionMetadata]:
    results: List[FunctionMetadata] = []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return results

    lines = content.splitlines()

    def _get_snippet(start: int, end: int) -> str:
        snippet = "\n".join(lines[start - 1:end])
        return snippet[:MAX_SNIPPET_CHARS]

    def _get_docstring(node) -> str:
        if (
            isinstance(node.body, list)
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            return node.body[0].value.value.strip()
        return ""

    def _get_decorators(node) -> List[str]:
        decs = []
        for d in node.decorator_list:
            if isinstance(d, ast.Name):
                decs.append(d.id)
            elif isinstance(d, ast.Attribute):
                decs.append(
                    f"{d.value.id}.{d.attr}"
                    if isinstance(d.value, ast.Name) else d.attr
                )
            elif isinstance(d, ast.Call):
                if isinstance(d.func, ast.Name):
                    decs.append(d.func.id)
        return decs

    def _get_params(func_node) -> List[FunctionParameter]:
        params = []
        args = func_node.args
        all_args = args.args + args.posonlyargs + args.kwonlyargs
        if args.vararg:
            all_args.append(args.vararg)
        if args.kwarg:
            all_args.append(args.kwarg)

        for arg in all_args:
            annotation = ""
            if arg.annotation:
                try:
                    annotation = ast.unparse(arg.annotation)
                except Exception:
                    pass
            params.append(FunctionParameter(name=arg.arg, type_hint=annotation))
        return params

    def _get_return_type(func_node) -> str:
        if func_node.returns:
            try:
                return ast.unparse(func_node.returns)
            except Exception:
                pass
        return ""

    # Walk tree for function definitions
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Find parent class if any
            class_name = ""
            for parent in ast.walk(tree):
                if isinstance(parent, ast.ClassDef):
                    for item in parent.body:
                        if item is node:
                            class_name = parent.name
                            break

            end_line = getattr(node, "end_lineno", node.lineno)
            fn = FunctionMetadata(
                function_id=_function_id(rel, node.name, class_name),
                file_path=rel,
                language="Python",
                name=node.name,
                class_name=class_name,
                line_start=node.lineno,
                line_end=end_line,
                parameters=_get_params(node),
                return_type=_get_return_type(node),
                docstring=_get_docstring(node),
                decorators=_get_decorators(node),
                is_async=isinstance(node, ast.AsyncFunctionDef),
                is_static=any(
                    d == "staticmethod" for d in _get_decorators(node)
                ),
                source_snippet=_get_snippet(node.lineno, end_line),
            )
            results.append(fn)

    return results


# ---------------------------------------------------------------------------
# Java extraction via regex
# ---------------------------------------------------------------------------

_JAVA_METHOD_RE = re.compile(
    r'(?:(public|private|protected|static|final|abstract|synchronized)\s+)*'
    r'([\w<>\[\],\s]+?)\s+'
    r'(\w+)\s*\(([^)]*)\)\s*(?:throws\s+[\w,\s]+)?\s*\{',
    re.MULTILINE,
)

_JAVA_CLASS_RE = re.compile(r'(?:public\s+)?class\s+(\w+)', re.MULTILINE)


def _extract_java_functions(content: str, rel: str) -> List[FunctionMetadata]:
    results: List[FunctionMetadata] = []
    lines = content.splitlines()

    class_match = _JAVA_CLASS_RE.search(content)
    class_name = class_match.group(1) if class_match else ""

    for m in _JAVA_METHOD_RE.finditer(content):
        name = m.group(3)
        if name in ("if", "for", "while", "switch", "catch", "try"):
            continue

        param_str = m.group(4).strip()
        params = []
        if param_str:
            for part in param_str.split(","):
                tokens = part.strip().split()
                if len(tokens) >= 2:
                    params.append(FunctionParameter(
                        name=tokens[-1].strip("[]"),
                        type_hint=" ".join(tokens[:-1]),
                    ))

        line_num = content[:m.start()].count("\n") + 1
        end_line = min(line_num + 20, len(lines))
        snippet = "\n".join(lines[line_num - 1:end_line])

        results.append(FunctionMetadata(
            function_id=_function_id(rel, name, class_name),
            file_path=rel,
            language="Java",
            name=name,
            class_name=class_name,
            line_start=line_num,
            line_end=end_line,
            parameters=params,
            is_static="static" in (m.group(0) or ""),
            source_snippet=snippet[:MAX_SNIPPET_CHARS],
        ))

    return results


# ---------------------------------------------------------------------------
# JavaScript / TypeScript extraction via regex
# ---------------------------------------------------------------------------

_JS_FUNC_RE = re.compile(
    r'(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)|'
    r'(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?\(([^)]*)\)\s*=>|'
    r'(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?function\s*\(([^)]*)\)',
    re.MULTILINE,
)


def _extract_js_functions(
    content: str, rel: str, lang: str = "JavaScript"
) -> List[FunctionMetadata]:
    results: List[FunctionMetadata] = []
    lines = content.splitlines()

    for m in _JS_FUNC_RE.finditer(content):
        name = m.group(1) or m.group(3) or m.group(5)
        raw_params = m.group(2) or m.group(4) or m.group(6) or ""
        if not name:
            continue

        params = []
        for p in raw_params.split(","):
            p = p.strip()
            if p:
                colon_idx = p.find(":")
                if colon_idx >= 0:
                    params.append(FunctionParameter(
                        name=p[:colon_idx].strip(),
                        type_hint=p[colon_idx + 1:].strip(),
                    ))
                else:
                    params.append(FunctionParameter(
                        name=p.split("=")[0].strip()
                    ))

        line_num = content[:m.start()].count("\n") + 1
        end_line = min(line_num + 15, len(lines))
        snippet = "\n".join(lines[line_num - 1:end_line])
        is_async = "async" in m.group(0)

        results.append(FunctionMetadata(
            function_id=_function_id(rel, name),
            file_path=rel,
            language=lang,
            name=name,
            line_start=line_num,
            line_end=end_line,
            parameters=params,
            is_async=is_async,
            source_snippet=snippet[:MAX_SNIPPET_CHARS],
        ))

    return results


# ---------------------------------------------------------------------------
# C extraction via regex
# ---------------------------------------------------------------------------

_C_FUNC_RE = re.compile(
    r'^([\w\s\*]+?)\s+(\w+)\s*\(([^)]*)\)\s*\{',
    re.MULTILINE,
)

_C_KEYWORDS = {
    "if", "for", "while", "switch", "else", "do", "return",
    "sizeof", "typedef", "struct", "enum", "union",
}


def _extract_c_functions(content: str, rel: str) -> List[FunctionMetadata]:
    results: List[FunctionMetadata] = []
    lines = content.splitlines()

    for m in _C_FUNC_RE.finditer(content):
        return_type = m.group(1).strip()
        name = m.group(2).strip()
        if name in _C_KEYWORDS or return_type in _C_KEYWORDS:
            continue

        raw_params = m.group(3).strip()
        params = []
        if raw_params and raw_params != "void":
            for p in raw_params.split(","):
                tokens = p.strip().split()
                if tokens:
                    params.append(FunctionParameter(
                        name=tokens[-1].strip("*"),
                        type_hint=" ".join(tokens[:-1]),
                    ))

        line_num = content[:m.start()].count("\n") + 1
        end_line = min(line_num + 20, len(lines))
        snippet = "\n".join(lines[line_num - 1:end_line])

        results.append(FunctionMetadata(
            function_id=_function_id(rel, name),
            file_path=rel,
            language="C",
            name=name,
            return_type=return_type,
            line_start=line_num,
            line_end=end_line,
            parameters=params,
            source_snippet=snippet[:MAX_SNIPPET_CHARS],
        ))

    return results


# ---------------------------------------------------------------------------
# Class extraction helpers
# ---------------------------------------------------------------------------

def _extract_python_classes(content: str, rel: str) -> List[Dict]:
    classes: List[Dict] = []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return classes

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            bases = []
            for b in node.bases:
                try:
                    bases.append(ast.unparse(b))
                except Exception:
                    pass
            methods = [
                item.name
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            classes.append({
                "name": node.name,
                "file_path": rel,
                "language": "Python",
                "line_start": node.lineno,
                "line_end": getattr(node, "end_lineno", node.lineno),
                "bases": bases,
                "methods": methods,
            })

    return classes


_JAVA_CLASS_FULL_RE = re.compile(
    r'(?:public\s+)?(?:abstract\s+)?class\s+(\w+)'
    r'(?:\s+extends\s+(\w+))?'
    r'(?:\s+implements\s+([\w,\s]+))?\s*\{',
    re.MULTILINE,
)


def _extract_java_classes(content: str, rel: str) -> List[Dict]:
    classes: List[Dict] = []
    for m in _JAVA_CLASS_FULL_RE.finditer(content):
        name = m.group(1)
        extends = m.group(2) or ""
        implements = m.group(3) or ""
        bases = []
        if extends:
            bases.append(extends)
        if implements:
            bases.extend(i.strip() for i in implements.split(",") if i.strip())
        line_num = content[:m.start()].count("\n") + 1
        classes.append({
            "name": name,
            "file_path": rel,
            "language": "Java",
            "line_start": line_num,
            "line_end": line_num,
            "bases": bases,
            "methods": [],
        })
    return classes


_JS_CLASS_RE = re.compile(
    r'(?:export\s+)?class\s+(\w+)(?:\s+extends\s+(\w+))?\s*\{',
    re.MULTILINE,
)


def _extract_js_classes(content: str, rel: str, lang: str) -> List[Dict]:
    classes: List[Dict] = []
    for m in _JS_CLASS_RE.finditer(content):
        name = m.group(1)
        extends = m.group(2) or ""
        bases = [extends] if extends else []
        line_num = content[:m.start()].count("\n") + 1
        classes.append({
            "name": name,
            "file_path": rel,
            "language": lang,
            "line_start": line_num,
            "line_end": line_num,
            "bases": bases,
            "methods": [],
        })
    return classes


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def _extract_from_file(path: Path, root: Path):
    """Return (functions, classes) extracted from a single file."""
    ext = path.suffix.lower()
    lang = LANG_EXT_MAP.get(ext)
    if not lang:
        return [], []

    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return [], []

    rel = str(path.relative_to(root)).replace("\\", "/")

    functions: List[FunctionMetadata] = []
    classes: List[Dict] = []

    if lang == "Python":
        functions = _extract_python_functions(content, rel)
        classes = _extract_python_classes(content, rel)
    elif lang == "Java":
        functions = _extract_java_functions(content, rel)
        classes = _extract_java_classes(content, rel)
    elif lang in ("JavaScript", "TypeScript"):
        functions = _extract_js_functions(content, rel, lang)
        classes = _extract_js_classes(content, rel, lang)
    elif lang == "C":
        functions = _extract_c_functions(content, rel)
        # C has no class concept; structs could be extracted but skipped here

    return functions, classes


# ---------------------------------------------------------------------------
# Complexity computation
# ---------------------------------------------------------------------------

def _compute_complexity(fn: FunctionMetadata) -> int:
    """Simple line-count complexity for a function."""
    return max(1, fn.line_end - fn.line_start + 1)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_analysis(job_id: str) -> None:
    """
    Phase 2 entry point. Orchestrates full code analysis:
      1. Detect languages
      2. Parse AST to extract functions and classes
      3. Run static analysis
      4. Save results to metadata_registry/
      5. Chain to Phase 3 (Intent Generation)

    Transitions: ANALYZING -> INTENT_GENERATED
    """
    job = get_job(job_id)
    if not job:
        return

    _log(job_id, "[ANALYSIS] Phase 2 - Code Analysis started...")

    try:
        root = get_extracted_path(job_id)
        meta_dir = get_metadata_registry_path(job_id)
        ast_cache_dir = get_ast_cache_path(job_id)

        # --- Step 1: Detect languages ---
        languages = await asyncio.to_thread(detect_languages, root)
        lang_str = ", ".join(languages) if languages else "none"
        _log(job_id, f"[ANALYSIS] Languages detected: {lang_str}")

        # --- Step 2: Extract functions and classes ---
        all_functions: List[FunctionMetadata] = []
        all_classes: List[Dict] = []
        lang_counts: Dict[str, int] = {}
        file_count = 0
        complexity_map: Dict[str, int] = {}

        for path in sorted(_iter_files_safe(root)):
            if not path.is_file():
                continue

            fns, cls = await asyncio.to_thread(_extract_from_file, path, root)
            if fns:
                all_functions.extend(fns)
                for fn in fns:
                    lang_counts[fn.language] = lang_counts.get(fn.language, 0) + 1
                    complexity_map[fn.function_id] = _compute_complexity(fn)
                file_count += 1

                # Cache per-file results
                rel_key = str(path.relative_to(root)).replace("\\", "/").replace("/", "_")
                cache_file = ast_cache_dir / f"{rel_key}.json"
                try:
                    cache_file.write_text(
                        json.dumps(
                            [f.model_dump() for f in fns],
                            ensure_ascii=False, indent=2,
                        ),
                        encoding="utf-8",
                    )
                except Exception:
                    pass

            if cls:
                all_classes.extend(cls)

        _log(job_id, (
            f"[ANALYSIS] Extracted {len(all_functions)} functions and "
            f"{len(all_classes)} classes from {file_count} files"
        ))

        # --- Step 3: Run static analysis ---
        _log(job_id, "[ANALYSIS] Running static analysis...")
        scan_result: ScanResult = await asyncio.to_thread(
            run_static_analysis, root
        )
        scan_result.languages = languages
        _log(job_id, (
            f"[ANALYSIS] Static analysis complete - "
            f"{scan_result.file_count} files, "
            f"{len(scan_result.frameworks)} frameworks, "
            f"{len(scan_result.build_systems)} build systems"
        ))

        # --- Step 4: Build and save registries ---
        registry = FunctionRegistry(
            job_id=job_id,
            functions=all_functions,
            total_count=len(all_functions),
            language_counts=lang_counts,
        )

        # Save functions.json
        functions_file = meta_dir / "functions.json"
        functions_file.write_text(
            json.dumps(registry.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Save classes.json
        classes_file = meta_dir / "classes.json"
        classes_file.write_text(
            json.dumps(all_classes, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Save analysis_results.json
        analysis_results = {
            "job_id": job_id,
            "languages": languages,
            "function_count": len(all_functions),
            "class_count": len(all_classes),
            "file_count": file_count,
            "language_counts": lang_counts,
            "complexity": complexity_map,
            "scan_result": scan_result.model_dump(),
        }
        analysis_file = meta_dir / "analysis_results.json"
        analysis_file.write_text(
            json.dumps(analysis_results, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # --- Step 5: Update job ---
        job = get_job(job_id)
        if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
            return

        job.languages = languages
        job.scan_result = scan_result
        job.function_registry = registry.model_dump()
        job.metrics.function_count = len(all_functions)
        update_job(job)

        _log(job_id, "[ANALYSIS] Phase 2 complete. All results saved to metadata_registry/")

        # --- Step 6: Chain to Phase 3 (Intent Generation) ---
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            _log(job_id, "[ANALYSIS] Handoff -> Phase 3 (Intent Generation)")
            from intent_engine.intent_generator import run_intent_generation
            await run_intent_generation(job_id)

    except Exception as exc:
        _fail(job_id, f"Analysis failed: {exc}")
