from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from pydantic import BaseModel, Field
import uuid


class ReadinessCheck(BaseModel):
    name: str = ""
    passed: bool = False
    score: float = 0.0
    weight: float = 0.0
    detail: str = ""


class ReadinessReport(BaseModel):
    checks: List["ReadinessCheck"] = []
    overall_score: float = 0.0
    verdict: str = "unknown"
    summary: str = ""


class SecurityIssue(BaseModel):
    severity: str = "medium"
    category: str = "other"
    title: str = ""
    explanation: str = ""
    affected_files: List[str] = []
    fixed: bool = False
    fix_applied: str = ""
    fix_explanation: str = ""


class SecurityReport(BaseModel):
    issues: List[SecurityIssue] = []
    overall_risk: str = "unknown"
    summary: str = ""
    scanned_files: int = 0


class LanguageTools(BaseModel):
    language: str = ""
    test_framework: str = ""
    coverage_tool: str = ""
    build_tool: str = ""
    test_command: str = ""
    coverage_command: str = ""
    build_command: str = ""
    docker_image: str = ""
    test_files: List[str] = []
    config_detected: Dict[str, bool] = {}


class ToolProfile(BaseModel):
    languages: List[LanguageTools] = []
    primary_language: str = ""
    docker_image: str = ""


class ScanResult(BaseModel):
    file_count: int = 0
    languages: List[str] = []
    dependencies: Dict[str, List[str]] = {}
    source_directories: List[str] = []
    frameworks: List[str] = []
    build_systems: List[str] = []


class JobStatus(str, Enum):
    """Pipeline statuses matching CLAUDE.md 13-phase architecture."""
    PENDING = "pending"
    # Phase 1 - Project Upload
    UPLOADED = "uploaded"
    # Phase 2 - Code Analysis
    ANALYZING = "analyzing"
    # Phase 3 - Intent Generation
    INTENT_GENERATED = "intent_generated"
    # Phase 4 - Behavior Extraction
    BEHAVIOR_ANALYZED = "behavior_analyzed"
    # Phase 5 - Intent vs Behavior Comparison
    LOGIC_ANALYZED = "logic_analyzed"
    # Phase 6 - Test Generation
    TEST_GENERATED = "test_generated"
    # Phase 7 - Test Execution
    TEST_EXECUTED = "test_executed"
    # Phase 8 - Autonomous Improvement Loop
    IMPROVING = "improving"
    # Phase 9 - Security Analysis
    SECURITY_ANALYSIS = "security_analysis"
    # Phase 10 - Deployment Readiness
    READINESS_CHECK = "readiness_check"
    # Phase 11 - Documentation Generation
    GENERATING_DOCS = "generating_docs"
    # Phase 12 - Final Report
    REPORTING = "reporting"
    # Phase 13 - Artifact Packaging
    PACKAGING = "packaging"
    # Terminal states
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Metrics(BaseModel):
    coverage: float = 0.0
    pass_rate: float = 0.0
    failure_rate: float = 0.0
    improvement_pct: float = 0.0
    security_issues: int = 0
    readiness_score: float = 0.0
    deployment_score: float = 0.0
    iteration: int = 0
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    build_success: bool = False
    function_count: int = 0
    intent_count: int = 0
    behavior_count: int = 0
    mismatch_count: int = 0
    function_test_count: int = 0
    functions_improved: int = 0


class Job(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: JobStatus = JobStatus.PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    workspace_path: str = ""
    languages: List[str] = []
    metrics: Metrics = Field(default_factory=Metrics)
    current_stage: str = "pending"
    error_message: Optional[str] = None
    input_type: str = ""
    input_name: str = ""
    scan_result: Optional[ScanResult] = None
    tool_profile: Optional[ToolProfile] = None
    generated_test_files: List[str] = []
    security_report: Optional[SecurityReport] = None
    readiness_report: Optional[ReadinessReport] = None
    function_registry: Optional[Any] = None
    intent_registry: Optional[Any] = None
    behavior_registry: Optional[Any] = None
    mismatch_report: Optional[Any] = None


# ---------------------------------------------------------------------------
# In-memory job cache (write-through to SQLite)
# ---------------------------------------------------------------------------

_jobs: Dict[str, Job] = {}


def _persist(job: Job) -> None:
    """Write job to SQLite. Silently ignores errors so the pipeline is not blocked."""
    try:
        from database.db import save_job  # lazy import avoids circular deps
        save_job(
            job.id,
            job.status.value,
            job.model_dump_json(),
            job.created_at.isoformat(),
            job.updated_at.isoformat(),
        )
    except Exception:
        pass


def load_jobs_from_db() -> None:
    """
    Load all persisted jobs from SQLite into the in-memory cache.
    Called once at startup so jobs survive server restarts.
    """
    try:
        from database.db import load_all_jobs
        for data_str in load_all_jobs():
            try:
                job = Job.model_validate_json(data_str)
                _jobs[job.id] = job
            except Exception:
                pass
    except Exception:
        pass


def create_job(input_type: str, input_name: str) -> Job:
    job = Job(input_type=input_type, input_name=input_name)
    _jobs[job.id] = job
    _persist(job)
    return job


def get_job(job_id: str) -> Optional[Job]:
    return _jobs.get(job_id)


def update_job(job: Job) -> Job:
    job.updated_at = datetime.now(timezone.utc)
    _jobs[job.id] = job
    _persist(job)
    return job


def list_jobs() -> List[Job]:
    return list(_jobs.values())
