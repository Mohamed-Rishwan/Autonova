"""
Function-level intelligence models for AUTONOVA.
Matches CLAUDE.md Section 10 (intent format) and Section 11 (behavior).
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel


class FunctionParameter(BaseModel):
    name: str = ""
    type_hint: str = ""
    default_value: str = ""


class FunctionMetadata(BaseModel):
    """Raw data extracted from source code via AST / regex parsing."""
    function_id: str = ""
    file_path: str = ""
    language: str = ""
    name: str = ""
    class_name: str = ""
    line_start: int = 0
    line_end: int = 0
    parameters: List[FunctionParameter] = []
    return_type: str = ""
    docstring: str = ""
    decorators: List[str] = []
    is_async: bool = False
    is_static: bool = False
    source_snippet: str = ""


class FunctionIntent(BaseModel):
    """AI-generated intent per CLAUDE.md Section 10 output format."""
    function_id: str = ""
    purpose: str = ""
    inputs: str = ""
    outputs: str = ""
    edge_cases: List[str] = []
    side_effects: List[str] = []
    failure_conditions: List[str] = []
    test_focus: List[str] = []
    model_used: str = ""


class FunctionBehavior(BaseModel):
    """AST-derived actual behavior per CLAUDE.md Section 11."""
    function_id: str = ""
    operators: List[str] = []
    return_statements: List[str] = []
    control_flow: List[str] = []
    dependency_calls: List[str] = []
    variables_used: List[str] = []
    raises: List[str] = []
    actual_summary: str = ""


class BehaviorComparison(BaseModel):
    """Result of comparing intent vs behavior per CLAUDE.md Section 12."""
    function_id: str = ""
    comparison_status: str = ""
    has_mismatch: bool = False
    mismatch_type: str = ""
    severity: str = "low"
    explanation: str = ""
    suggested_fix: str = ""


class FunctionRegistry(BaseModel):
    job_id: str = ""
    functions: List[FunctionMetadata] = []
    total_count: int = 0
    language_counts: Dict[str, int] = {}


class IntentRegistry(BaseModel):
    job_id: str = ""
    intents: Dict[str, FunctionIntent] = {}


class BehaviorRegistry(BaseModel):
    job_id: str = ""
    behaviors: Dict[str, FunctionBehavior] = {}


class MismatchReport(BaseModel):
    job_id: str = ""
    comparisons: List[BehaviorComparison] = []
    mismatch_count: int = 0
    critical_count: int = 0
    high_count: int = 0
