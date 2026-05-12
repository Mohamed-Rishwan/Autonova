"""
Phase 4 - Behavior Extraction

Extracts actual behavior from code using AST analysis (no AI).

For each function in the registry, extracts:
  - operators used
  - return statements
  - control flow constructs
  - dependency calls (function/method calls)
  - variables used
  - exceptions raised
  - actual behavior summary

Python uses the ast module with a visitor pattern.
Java/JS/C use regex-based extraction.

Saves results to behavior_registry/behaviors.json.

On success, sets status to LOGIC_ANALYZED and chains to Phase 5
(comparison_engine.intent_behavior_comparator.run_comparison).
"""

import ast
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

from models.job import get_job, update_job, JobStatus
from models.function import (
    FunctionMetadata, FunctionRegistry, FunctionBehavior, BehaviorRegistry,
)
from services.workspace import (
    get_extracted_path,
    get_metadata_registry_path,
    append_log,
)
from behavior_engine.behavior_registry import save_behavior_registry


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


# ---------------------------------------------------------------------------
# Python behavior extraction using ast visitor
# ---------------------------------------------------------------------------

class _PythonBehaviorVisitor(ast.NodeVisitor):
    """AST visitor that extracts behavioral features from a Python function."""

    def __init__(self):
        self.operators: List[str] = []
        self.return_statements: List[str] = []
        self.control_flow: List[str] = []
        self.dependency_calls: List[str] = []
        self.variables_used: Set[str] = set()
        self.raises: List[str] = []

    def visit_BinOp(self, node):
        op_map = {
            ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
            ast.Mod: "%", ast.Pow: "**", ast.FloorDiv: "//",
            ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
            ast.LShift: "<<", ast.RShift: ">>",
        }
        op_name = op_map.get(type(node.op), str(type(node.op).__name__))
        if op_name not in self.operators:
            self.operators.append(op_name)
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        op_name = "and" if isinstance(node.op, ast.And) else "or"
        if op_name not in self.operators:
            self.operators.append(op_name)
        self.generic_visit(node)

    def visit_UnaryOp(self, node):
        op_map = {
            ast.Not: "not", ast.UAdd: "+", ast.USub: "-", ast.Invert: "~",
        }
        op_name = op_map.get(type(node.op), str(type(node.op).__name__))
        if op_name not in self.operators:
            self.operators.append(op_name)
        self.generic_visit(node)

    def visit_Compare(self, node):
        op_map = {
            ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=",
            ast.Gt: ">", ast.GtE: ">=", ast.Is: "is", ast.IsNot: "is not",
            ast.In: "in", ast.NotIn: "not in",
        }
        for op in node.ops:
            op_name = op_map.get(type(op), str(type(op).__name__))
            if op_name not in self.operators:
                self.operators.append(op_name)
        self.generic_visit(node)

    def visit_Return(self, node):
        try:
            ret_str = ast.unparse(node) if node.value else "return"
            self.return_statements.append(ret_str[:200])
        except Exception:
            self.return_statements.append("return <unparseable>")
        self.generic_visit(node)

    def visit_If(self, node):
        self.control_flow.append("if")
        self.generic_visit(node)

    def visit_For(self, node):
        self.control_flow.append("for")
        self.generic_visit(node)

    def visit_While(self, node):
        self.control_flow.append("while")
        self.generic_visit(node)

    def visit_Try(self, node):
        self.control_flow.append("try/except")
        self.generic_visit(node)

    def visit_With(self, node):
        self.control_flow.append("with")
        self.generic_visit(node)

    def visit_Assert(self, node):
        self.control_flow.append("assert")
        self.generic_visit(node)

    def visit_Call(self, node):
        try:
            call_str = ast.unparse(node.func)
            if call_str not in self.dependency_calls:
                self.dependency_calls.append(call_str[:100])
        except Exception:
            pass
        self.generic_visit(node)

    def visit_Name(self, node):
        self.variables_used.add(node.id)
        self.generic_visit(node)

    def visit_Raise(self, node):
        if node.exc:
            try:
                exc_str = ast.unparse(node.exc)
                self.raises.append(exc_str[:100])
            except Exception:
                self.raises.append("unknown exception")
        else:
            self.raises.append("re-raise")
        self.generic_visit(node)


def _extract_python_behavior(fn: FunctionMetadata, content: str) -> FunctionBehavior:
    """Extract behavior from a Python function using AST visitor."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return FunctionBehavior(
            function_id=fn.function_id,
            actual_summary="Could not parse Python source (SyntaxError)",
        )

    # Find the target function node
    target_node = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == fn.name and node.lineno == fn.line_start:
                target_node = node
                break

    if not target_node:
        # Fallback: match by name only
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name == fn.name:
                    target_node = node
                    break

    if not target_node:
        return FunctionBehavior(
            function_id=fn.function_id,
            actual_summary=f"Function '{fn.name}' not found in AST",
        )

    visitor = _PythonBehaviorVisitor()
    visitor.visit(target_node)

    # Build summary
    parts = []
    if visitor.return_statements:
        parts.append(f"Returns: {'; '.join(visitor.return_statements[:3])}")
    if visitor.control_flow:
        cf_unique = list(dict.fromkeys(visitor.control_flow))
        parts.append(f"Control flow: {', '.join(cf_unique)}")
    if visitor.operators:
        parts.append(f"Operators: {', '.join(visitor.operators[:10])}")
    if visitor.raises:
        parts.append(f"Raises: {', '.join(visitor.raises)}")
    if visitor.dependency_calls:
        parts.append(f"Calls: {', '.join(visitor.dependency_calls[:5])}")

    summary = ". ".join(parts) if parts else "Empty function body"

    return FunctionBehavior(
        function_id=fn.function_id,
        operators=visitor.operators,
        return_statements=visitor.return_statements,
        control_flow=list(dict.fromkeys(visitor.control_flow)),
        dependency_calls=visitor.dependency_calls,
        variables_used=sorted(visitor.variables_used),
        raises=visitor.raises,
        actual_summary=summary,
    )


# ---------------------------------------------------------------------------
# Regex-based behavior extraction for Java/JS/C
# ---------------------------------------------------------------------------

_OPERATOR_RE = re.compile(r'(?<!=)([+\-*/%&|^~]|<<|>>|==|!=|<=|>=|<|>|&&|\|\||!(?!=))')
_RETURN_RE = re.compile(r'return\s+([^;]+);')
_CALL_RE = re.compile(r'(\w+(?:\.\w+)*)\s*\(')
_RAISE_RE = re.compile(r'throw\s+(?:new\s+)?(\w+)')
_CONTROL_FLOW_KEYWORDS = {"if", "else", "for", "while", "switch", "case", "try", "catch", "finally"}


def _extract_regex_behavior(fn: FunctionMetadata, snippet: str) -> FunctionBehavior:
    """Extract behavior from a code snippet using regex (Java/JS/C)."""
    operators: List[str] = []
    for m in _OPERATOR_RE.finditer(snippet):
        op = m.group(1)
        if op not in operators:
            operators.append(op)

    return_statements = [m.group(0).strip()[:200] for m in _RETURN_RE.finditer(snippet)]

    # Control flow
    control_flow: List[str] = []
    words = set(re.findall(r'\b(\w+)\b', snippet))
    for kw in _CONTROL_FLOW_KEYWORDS:
        if kw in words:
            control_flow.append(kw)

    # Dependency calls
    calls = []
    for m in _CALL_RE.finditer(snippet):
        call_name = m.group(1)
        # Filter out keywords
        if call_name not in _CONTROL_FLOW_KEYWORDS and call_name not in ("return", "new"):
            if call_name not in calls:
                calls.append(call_name[:100])

    # Raises/throws
    raises = [m.group(1) for m in _RAISE_RE.finditer(snippet)]

    # Variables (simple extraction)
    # Match assignments like: type name = ... or name = ...
    var_re = re.compile(r'\b(\w+)\s*=[^=]')
    variables = list(dict.fromkeys(
        m.group(1) for m in var_re.finditer(snippet)
        if m.group(1) not in _CONTROL_FLOW_KEYWORDS
    ))

    # Build summary
    parts = []
    if return_statements:
        parts.append(f"Returns: {'; '.join(return_statements[:3])}")
    if control_flow:
        parts.append(f"Control flow: {', '.join(control_flow)}")
    if operators:
        parts.append(f"Operators: {', '.join(operators[:10])}")
    if raises:
        parts.append(f"Throws: {', '.join(raises)}")
    if calls:
        parts.append(f"Calls: {', '.join(calls[:5])}")

    summary = ". ".join(parts) if parts else "Could not determine behavior from snippet"

    return FunctionBehavior(
        function_id=fn.function_id,
        operators=operators,
        return_statements=return_statements,
        control_flow=control_flow,
        dependency_calls=calls,
        variables_used=variables[:20],
        raises=raises,
        actual_summary=summary,
    )


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def _extract_behavior_for_function(
    fn: FunctionMetadata, root: Path
) -> FunctionBehavior:
    """Extract behavior for a single function."""
    if fn.language == "Python":
        # Read full file for AST-based extraction
        file_path = root / fn.file_path.replace("/", "\\") if "\\" in str(root) else root / fn.file_path
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return FunctionBehavior(
                function_id=fn.function_id,
                actual_summary=f"Could not read source file: {fn.file_path}",
            )
        return _extract_python_behavior(fn, content)
    else:
        # Use snippet-based regex extraction for Java/JS/C
        snippet = fn.source_snippet or ""
        if not snippet:
            return FunctionBehavior(
                function_id=fn.function_id,
                actual_summary=f"No source snippet available for {fn.name}",
            )
        return _extract_regex_behavior(fn, snippet)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_behavior_extraction(job_id: str) -> None:
    """
    Phase 4 entry point. Extracts actual behavior for all functions.

    Loads the function registry from metadata_registry/functions.json,
    performs AST-based analysis (Python) or regex-based analysis (Java/JS/C),
    and saves results to behavior_registry/behaviors.json.

    Transitions: BEHAVIOR_ANALYZED -> LOGIC_ANALYZED
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 4 status
    job.status = JobStatus.BEHAVIOR_ANALYZED
    job.current_stage = "behavior_analyzed"
    update_job(job)
    _log(job_id, "[BEHAVIOR] Phase 4 - Behavior Extraction started...")

    try:
        root = get_extracted_path(job_id)

        # Load function registry
        meta_dir = get_metadata_registry_path(job_id)
        functions_file = meta_dir / "functions.json"
        if not functions_file.exists():
            raise FileNotFoundError(
                "Function registry not found at metadata_registry/functions.json. "
                "Run Phase 2 (Code Analysis) first."
            )

        raw = json.loads(functions_file.read_text(encoding="utf-8"))
        func_registry = FunctionRegistry(**raw)

        if not func_registry.functions:
            _log(job_id, "[BEHAVIOR] No functions in registry. Skipping behavior extraction.")
            all_behaviors: Dict[str, FunctionBehavior] = {}
        else:
            _log(job_id, (
                f"[BEHAVIOR] Extracting behavior for {len(func_registry.functions)} functions..."
            ))

            all_behaviors = {}
            processed = 0

            for fn in func_registry.functions:
                behavior = await asyncio.to_thread(
                    _extract_behavior_for_function, fn, root
                )
                all_behaviors[fn.function_id] = behavior
                processed += 1

                if processed % 25 == 0 or processed == len(func_registry.functions):
                    _log(job_id, (
                        f"[BEHAVIOR] Progress: {processed}/{len(func_registry.functions)} "
                        f"functions analyzed"
                    ))

        # Save behavior registry
        behavior_registry = BehaviorRegistry(
            job_id=job_id,
            behaviors=all_behaviors,
        )
        save_behavior_registry(job_id, behavior_registry)

        # Update job
        job = get_job(job_id)
        if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
            return

        job.behavior_registry = behavior_registry.model_dump()
        job.metrics.behavior_count = len(all_behaviors)
        update_job(job)

        _log(job_id, (
            f"[BEHAVIOR] Phase 4 complete. "
            f"Extracted behavior for {len(all_behaviors)} functions. "
            f"Saved to behavior_registry/behaviors.json"
        ))

        # Chain to Phase 5 (Intent vs Behavior Comparison)
        job = get_job(job_id)
        if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
            _log(job_id, "[BEHAVIOR] Handoff -> Phase 5 (Intent vs Behavior Comparison)")
            from comparison_engine.intent_behavior_comparator import run_comparison
            await run_comparison(job_id)

    except Exception as exc:
        _fail(job_id, f"Behavior extraction failed: {exc}")
