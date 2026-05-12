# AUTONOVA
### Autonomous AI-Powered Software Quality Improvement Platform

> **Final Year Project** | Status: In Development
> An end-to-end AI platform that ingests any software project, automatically generates tests, iteratively improves code quality, performs security analysis, evaluates deployment readiness, and produces a downloadable professional report — all without human intervention.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Technology Stack](#2-technology-stack)
3. [System Architecture](#3-system-architecture)
4. [Full Workflow — Step by Step](#4-full-workflow--step-by-step)
5. [Phase-by-Phase Breakdown](#5-phase-by-phase-breakdown)
6. [AI Engine](#6-ai-engine)
7. [Docker Execution Strategy](#7-docker-execution-strategy)
8. [API Reference](#8-api-reference)
9. [Data Models](#9-data-models)
10. [Frontend Dashboard](#10-frontend-dashboard)
11. [Directory Structure](#11-directory-structure)
12. [Setup and Running](#12-setup-and-running)
13. [Quality Thresholds](#13-quality-thresholds)
14. [Security Design](#14-security-design)
15. [Output Package](#15-output-package)

---

## 1. Project Overview

AUTONOVA is a web-based platform that acts as an **autonomous AI software engineering assistant**. A developer uploads any software project — as a local folder, ZIP archive, or Git repository URL — and AUTONOVA fully takes over:

- Scans the project structure and detects all programming languages
- Detects the correct testing frameworks, build tools, and coverage utilities
- Runs existing tests inside isolated Docker containers
- Uses an LLM (Groq `llama-3.3-70b-versatile`) to generate new test cases for uncovered code
- Iteratively re-runs tests, detects failures, and applies AI-suggested code fixes
- Continues the improvement loop until **code coverage ≥ 95%** and **failure rate ≤ 5%**
- Performs a full security vulnerability scan using AI reasoning
- Evaluates deployment readiness across 7 weighted criteria
- Generates a professional PDF report and a downloadable ZIP package

### Supported Languages

| Language   | Detection Signals                          | Test Framework     | Coverage Tool  |
|------------|--------------------------------------------|--------------------|----------------|
| Python     | `.py`, `requirements.txt`, `pyproject.toml`| pytest / unittest  | coverage.py    |
| Java       | `.java`, `pom.xml`, `build.gradle`         | JUnit 4/5, TestNG  | JaCoCo         |
| JavaScript | `.js`, `package.json`                      | Jest, Mocha, Vitest| nyc / c8       |
| TypeScript | `.ts`, `.tsx`                              | Jest, Vitest       | nyc / c8       |
| C          | `.c`, `.h`, `Makefile`, `CMakeLists.txt`   | CUnit, assert      | gcov / lcov    |

Mixed-language projects are fully supported.

---

## 2. Technology Stack

### Backend
- **FastAPI** (Python) — REST API, background task orchestration
- **Uvicorn** — ASGI server
- **Groq SDK** (`groq>=1.0.0`) — LLM API client for `llama-3.3-70b-versatile`
- **GitPython** — Git repository cloning
- **fpdf2** — PDF report generation
- **Pydantic v2** — data validation and models
- **python-dotenv** — environment variable management

### Frontend
- **React 18** + **Vite** — UI framework and build tool
- **Tailwind CSS** — utility-first styling
- **React Router v6** — client-side routing
- **Axios** — HTTP client for API calls
- **Lucide React** — icon library

### AI Engine
- **Groq** API with `llama-3.3-70b-versatile` model
- Used for: project understanding, test generation, failure analysis, code improvement, security scanning, deployment evaluation, report summarization

### Execution Environment
- **Docker** — isolated container execution for all builds and tests
- Custom Docker runners per language: `autonova-python-runner`, `autonova-java-runner`, `autonova-node-runner`, `autonova-c-runner`
- All subprocess calls use `asyncio.to_thread` + `subprocess.run` for Windows compatibility

---

## 3. System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER BROWSER                             │
│   Upload Page  ──────►  Dashboard Page  ──────►  Result Page   │
└──────────────────────────────┬──────────────────────────────────┘
                               │ HTTP (axios)
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                   FASTAPI BACKEND  :8000                        │
│                                                                 │
│  POST /upload-folder                GET /job/{id}/status        │
│  POST /upload-zip          ◄────►   GET /job/{id}/metrics       │
│  POST /upload-repo                  GET /job/{id}/logs          │
│                                     GET /job/{id}/summary       │
│                                     GET /job/{id}/security      │
│                                     GET /job/{id}/readiness     │
│                                     GET /job/{id}/download-*    │
│                                     POST /job/{id}/run-tests    │
│                                     POST /job/{id}/cancel       │
└──────────────────────────────┬──────────────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                    ▼
┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
│  SERVICE PIPELINE│  │   GROQ LLM API   │  │  DOCKER ENGINE   │
│                  │  │                  │  │                  │
│  ingestion       │  │  test generation │  │  python:3.12-slim│
│  scanner         │  │  code fixes      │  │  eclipse-temurin │
│  tool_detector   │  │  security scan   │  │  node:20-alpine  │
│  executor        │  │  readiness eval  │  │  gcc:latest      │
│  ai_test_gen     │  │  report summary  │  │                  │
│  improver        │  │                  │  │  Isolated runs   │
│  security_anal.  │  └──────────────────┘  │  Volume-mounted  │
│  readiness_check │                        │  workspace       │
│  reporter        │                        └──────────────────┘
└──────────────────┘
          │
          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    WORKSPACE  (per job)                         │
│  workspace/{job_id}/                                            │
│    input/             ← uploaded files                         │
│    extracted_project/ ← normalized project files               │
│    iterations/        ← iteration_N.json snapshots             │
│    final_project/     ← improved source + tests + reports      │
│    reports/           ← security.json, readiness.json, PDF     │
│    logs/pipeline.log  ← full timestamped log                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 4. Full Workflow — Step by Step

```
USER UPLOADS PROJECT
        │
        ▼
┌───────────────┐
│  1. INGESTION │  Upload folder / ZIP / Git URL
│               │  → normalize to extracted_project/
│               │  → strip common top-level prefix
└───────┬───────┘
        │
        ▼
┌───────────────┐
│  2. SCANNING  │  Recursive file scan
│               │  → detect languages (Python/Java/JS/TS/C)
│               │  → detect frameworks (Flask, React, Spring...)
│               │  → detect build systems (pip, maven, npm, make)
│               │  → find entry points, test dirs, config files
│               │  → parse dependencies (requirements.txt, package.json...)
└───────┬───────┘
        │
        ▼
┌───────────────────┐
│  3. TOOL DETECTION│  Per-language tool profile
│                   │  → select test framework (pytest / JUnit / Jest)
│                   │  → select coverage tool (coverage.py / JaCoCo / nyc)
│                   │  → build exact shell commands
│                   │  → pick Docker runner image
└───────┬───────────┘
        │
        ▼
┌───────────────────────┐
│  4. BASELINE EXECUTION│  Run tests in Docker (first time)
│                       │  → install dependencies
│                       │  → run existing tests with coverage
│                       │  → parse results (pass/fail/coverage%)
│                       │  → store baseline metrics
└───────┬───────────────┘
        │
        ▼
┌───────────────────────┐
│  5. AI TEST GENERATION│  Groq LLM reads source files
│                       │  → identifies uncovered functions
│                       │  → generates comprehensive test file
│                       │  → writes to extracted_project/tests/
│                       │  → supports pytest/JUnit/Jest/assert
└───────┬───────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────┐
│                IMPROVEMENT LOOP (max 3 iterations)       │
│                                                          │
│   ┌─────────────────────────────────────────────────┐   │
│   │  Run tests in Docker (original + generated)     │   │
│   │          ↓                                      │   │
│   │  Check thresholds:                              │   │
│   │    coverage ≥ 95% AND failure rate ≤ 5%?        │   │
│   │          ↓ NO                                   │   │
│   │  Groq analyzes failing tests + source code      │   │
│   │  Groq suggests targeted code fixes              │   │
│   │  Apply fixes to extracted_project/              │   │
│   │  Rebuild and retest in Docker                   │   │
│   │  Recalculate metrics                            │   │
│   │  Save iteration snapshot (iteration_N.json)     │   │
│   │          ↓                                      │   │
│   │  Loop continues... (max 3 iterations)           │   │
│   └─────────────────────────────────────────────────┘   │
│                                                          │
│  Improvement Score = 40% coverage + 35% pass rate       │
│                     + 25% failure reduction              │
└───────┬─────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────┐
│  6. SECURITY ANALYSIS │  Groq LLM scans all source files
│                       │  → detects: injection, hardcoded secrets,
│                       │     unsafe input, insecure file ops,
│                       │     dangerous system calls, risky memory use
│                       │  → assigns severity (critical/high/medium/low)
│                       │  → generates fix recommendations
│                       │  → saves security_report.json
└───────┬───────────────┘
        │
        ▼
┌───────────────────────┐
│  7. READINESS CHECK   │  7 weighted criteria evaluated
│                       │  → Build Success         (20%)
│                       │  → Dependency Validation (15%)
│                       │  → Code Quality          (15%)
│                       │  → Test Stability        (20%)
│                       │  → Config Readiness      (10%)
│                       │  → Documentation         (10%)
│                       │  → Security Status       (10%)
│                       │  → Verdict: ready / conditional / not_ready
└───────┬───────────────┘
        │
        ▼
┌───────────────────────┐
│  8. REPORTING         │  Assemble final package
│                       │  → copy improved source code
│                       │  → copy generated test files
│                       │  → generate PDF report (fpdf2)
│                       │  → bundle everything into ZIP
│                       │  → transition to COMPLETED
└───────┬───────────────┘
        │
        ▼
┌───────────────────────┐
│  9. DOWNLOAD / TEST   │  User can:
│                       │  → Download improved project ZIP
│                       │  → Download PDF report
│                       │  → Trigger a fresh test run in Docker
└───────────────────────┘
```

---

## 5. Phase-by-Phase Breakdown

### Phase 1 — Project Initialization
Sets up the FastAPI backend skeleton, React frontend, workspace system, and in-memory job store. Defines the full `JobStatus` enum covering all pipeline stages.

**JobStatus pipeline:**
```
PENDING → INGESTING → SCANNING → ANALYZING → RUNNING_TESTS
→ GENERATING_TESTS → IMPROVING → SECURITY_ANALYSIS
→ READINESS_CHECK → REPORTING → COMPLETED
```

### Phase 2 — Project Ingestion (`services/ingestion.py`)
Accepts three input types and normalizes them into `extracted_project/`:

- **Folder upload** — copies files via multipart form upload, strips common top-level prefix
- **ZIP upload** — extracts archive with path traversal protection, strips common prefix
- **Git repository** — shallow clone (`depth=1`) via GitPython, removes `.git/` directory

All ingestion runs as a FastAPI `BackgroundTask` — upload returns `202 Accepted` immediately while processing continues asynchronously.

### Phase 3 — Project Understanding (`services/scanner.py`)
Recursive scan of `extracted_project/` to build a `ScanResult`:

- **Language detection** by file extensions and indicator files
- **Framework detection**: Django, Flask, FastAPI, React, Vue, Express, Spring Boot, etc.
- **Build system detection**: pip, Poetry, Pipenv, Maven, Gradle, npm, yarn, pnpm, Make, CMake
- **Dependency parsing**: reads `requirements.txt`, `package.json`, `pom.xml`, `build.gradle`, `Pipfile`
- **Architecture mapping**: entry points, test directories, source directories, config files

### Phase 4 — Tool Detection (`services/tool_detector.py`)
Builds a `ToolProfile` for each detected language with exact shell commands:

- Selects test framework (checking config files and test file imports)
- Determines build tool and install command
- Assigns the appropriate Docker runner image
- Detects existing test files for style context

### Phase 5 — Baseline Execution (`services/executor.py`)
Runs the project inside Docker for the first time:

- Resolves or builds the Docker image (falls back to base image if custom build fails)
- Mounts `extracted_project/` as `/workspace` inside the container
- Executes install + test + coverage commands
- Parses results: passed tests, failed tests, coverage percentage, build status
- Stores all values as baseline metrics on the job

**Docker call pattern (Windows-safe):**
```python
def _sync():
    return subprocess.run(cmd, stdout=PIPE, stderr=PIPE, timeout=300)

returncode, output = await asyncio.to_thread(_sync)
```

### Phase 6 — AI Test Generation (`services/ai_test_generator.py`)
Uses Groq `llama-3.3-70b-versatile` to write new tests:

- Reads up to 36,000 characters of source files (skips test files, `node_modules`, `__pycache__`)
- Reads up to 3 existing test files as style reference
- Constructs a language-specific system prompt with strict rules
- Parses the LLM response for a fenced code block with `GENERATED_FILE:` comment
- Writes the generated test file directly into `extracted_project/`

**Output file locations:**
| Language   | Output Path                              |
|------------|------------------------------------------|
| Python     | `tests/test_generated.py`                |
| Java       | `src/test/java/GeneratedTest.java`       |
| JavaScript | `__tests__/generated.test.js`            |
| TypeScript | `__tests__/generated.test.ts`            |
| C          | `test_generated.c`                       |

### Phase 7 — Improvement Loop (`services/improver.py`)
Iterates up to 3 times, stopping early when both thresholds are met:

```
Coverage ≥ 95%  AND  Failure Rate ≤ 5%
```

Each iteration:
1. Run full test suite in Docker (original + generated tests)
2. If thresholds met → exit loop
3. Send failing test output + source code to Groq for diagnosis
4. Apply AI-suggested code fixes to files in `extracted_project/`
5. Re-run tests and recalculate metrics
6. Save snapshot to `iterations/iteration_N.json`

**Improvement score formula:**
```
improvement% = (coverage_gain × 0.40)
             + (pass_rate_gain × 0.35)
             + (failure_reduction × 0.25)
```

### Phase 8 — Security Analysis (`services/security_analyzer.py`)
AI-powered vulnerability scan using Groq JSON mode:

**Detects:**
- Unsafe input handling / injection vulnerabilities
- Hardcoded secrets and credentials
- Insecure file operations
- Unsafe system command execution (`os.system`, `exec`, `eval`)
- Insecure temporary files
- Risky memory usage (C programs: buffer overflows, use-after-free)
- Insecure dependency usage

Each issue includes: `severity`, `category`, `title`, `explanation`, `affected_files`, `recommendation`

**Overall risk levels:** `critical` | `high` | `medium` | `low` | `safe`

### Phase 9 — Deployment Readiness (`services/readiness_checker.py`)
Evaluates 7 weighted criteria to produce a readiness score (0–100):

| Check                 | Weight | What it verifies                                      |
|-----------------------|--------|-------------------------------------------------------|
| Build Success         | 20%    | Project compiled/ran successfully in Docker           |
| Dependency Validation | 15%    | All required packages are declared                    |
| Code Quality          | 15%    | Test coverage and pass rate above minimum             |
| Test Stability        | 20%    | Tests pass consistently, failure rate acceptable      |
| Config Readiness      | 10%    | Config files present (`.env.example`, settings, etc.) |
| Documentation         | 10%    | README or docs exist                                  |
| Security Status       | 10%    | No critical/high security issues remain               |

**Verdict:** `ready` (≥80) | `conditional` (50–79) | `not_ready` (<50)

### Phase 10 — Reporting (`services/reporter.py`)
Assembles and packages all outputs:

1. **final_project/** directory assembled:
   - `improved_source_code/` — full copy of improved project
   - `generated_tests/` — AI-generated test files
   - `reports/` — all JSON reports + PDF
   - `logs/` — full pipeline log

2. **PDF report** generated via `fpdf2`:
   - Cover page with 8 key metric boxes
   - Project overview table
   - Final test metrics
   - Improvement loop history table
   - Security findings table (color-coded by severity)
   - Deployment readiness checklist
   - Prioritized recommendations

3. **ZIP archive** created for one-click download

---

## 6. AI Engine

**Provider:** Groq
**Model:** `llama-3.3-70b-versatile`
**SDK:** `groq>=1.0.0`

The AI engine is used at 5 points in the pipeline:

| Stage              | Task                                                       | Mode        |
|--------------------|------------------------------------------------------------|-------------|
| Test Generation    | Write new test cases for uncovered source code             | Chat        |
| Failure Analysis   | Diagnose why tests fail and suggest fixes                  | Chat        |
| Code Improvement   | Apply targeted fixes to source files                       | Chat        |
| Security Analysis  | Scan code for vulnerabilities, output structured JSON      | JSON mode   |
| Readiness Eval.    | Assess project against deployment criteria                 | Chat        |

**Graceful degradation:** if `GROQ_API_KEY` is missing or the API returns an error, all AI steps are skipped and the pipeline continues without them.

---

## 7. Docker Execution Strategy

All code execution happens inside isolated Docker containers — never on the host machine.

### Runner Images

| Language         | Image                    | Base                  |
|------------------|--------------------------|-----------------------|
| Python           | `autonova-python-runner` | `python:3.12-slim`    |
| Java             | `autonova-java-runner`   | `eclipse-temurin:21-jdk` |
| JavaScript/TS    | `autonova-node-runner`   | `node:20-alpine`      |
| C                | `autonova-c-runner`      | `gcc:latest`          |

### Image Resolution Strategy
1. Check if custom `autonova-*-runner` image exists → use it
2. If not found → build it from `docker/<lang>-runner/Dockerfile`
3. If build fails → fall back to base image (`python:3.12-slim`, etc.)

### Container Security
- `--memory 1g` — capped memory
- `--cpus 2` — capped CPU
- `--rm` — auto-removed after run
- Named `autonova-{job_id[:12]}` — unique per job
- Project mounted read/write at `/workspace` only
- No host filesystem access beyond mounted volume

### Windows Compatibility
All Docker calls use `subprocess.run` inside `asyncio.to_thread()` to avoid the `NotImplementedError` that `asyncio.create_subprocess_exec` raises under uvicorn's event loop on Windows:

```python
async def _run_docker(image, workspace, command, job_id, timeout=300):
    def _sync():
        return subprocess.run(cmd, stdout=PIPE, stderr=PIPE, timeout=timeout)
    return await asyncio.to_thread(_sync)
```

---

## 8. API Reference

### Upload Endpoints

| Method | Path             | Description                          | Returns        |
|--------|------------------|--------------------------------------|----------------|
| POST   | `/upload-folder` | Upload project as individual files   | `{job_id, status}` |
| POST   | `/upload-zip`    | Upload compressed ZIP archive        | `{job_id, status}` |
| POST   | `/upload-repo`   | Provide Git repository URL           | `{job_id, status}` |

All uploads return **HTTP 202** immediately. Processing runs as a background task.

### Job Endpoints

| Method | Path                          | Description                          |
|--------|-------------------------------|--------------------------------------|
| GET    | `/job/{id}/status`            | Current status, stage, elapsed time  |
| GET    | `/job/{id}/metrics`           | Coverage, pass rate, scores          |
| GET    | `/job/{id}/logs`              | Timestamped pipeline log lines       |
| GET    | `/job/{id}/summary`           | File tree, scan result, tool profile |
| GET    | `/job/{id}/security`          | Security issues and risk level       |
| GET    | `/job/{id}/readiness`         | Deployment readiness checks + score  |
| GET    | `/job/{id}/download-project`  | Download improved project ZIP        |
| GET    | `/job/{id}/download-report`   | Download PDF report                  |
| POST   | `/job/{id}/run-tests`         | Trigger manual test run in Docker    |
| POST   | `/job/{id}/cancel`            | Cancel an in-progress job            |

### Frontend Polling
The dashboard polls every **5 seconds** while the job is active. Polling stops automatically when the job reaches a terminal state (`completed`, `failed`, `cancelled`).

---

## 9. Data Models

### Job
```python
class Job:
    id: str                          # UUID
    status: JobStatus                # current pipeline stage
    input_type: str                  # "folder" | "zip" | "repo"
    input_name: str                  # filename or URL
    languages: List[str]             # detected languages
    metrics: Metrics                 # coverage, pass rate, etc.
    scan_result: ScanResult          # Phase 3 output
    tool_profile: ToolProfile        # Phase 4 output
    generated_test_files: List[str]  # paths of AI-generated tests
    security_report: SecurityReport  # Phase 8 output
    readiness_report: ReadinessReport # Phase 9 output
```

### Metrics
```python
class Metrics:
    coverage: float        # code coverage percentage
    pass_rate: float       # test pass rate percentage
    failure_rate: float    # test failure rate percentage
    improvement_pct: float # weighted improvement score
    security_issues: int   # total issues found
    readiness_score: float # deployment readiness 0-100
    iteration: int         # how many improvement cycles ran
    total_tests: int
    passed_tests: int
    failed_tests: int
    build_success: bool
```

---

## 10. Frontend Dashboard

### Pages

**Upload Page** (`/`)
- Three-tab interface: Local Folder | ZIP File | Git Repository
- Drag-and-drop or file picker
- Immediate redirect to dashboard on submission

**Dashboard Page** (`/job/:id`)
- Auto-refreshes every 5 seconds while job is active
- Displays current pipeline stage with animated spinner
- Shows 6 live metric cards: Coverage, Pass Rate, Failure Rate, Improvement, Security Issues, Readiness Score
- Live scrolling log terminal (last 200 lines)
- Collapsible panels for: scan result, tool profile, iteration history table, security findings, readiness checklist
- Action buttons: Run Tests, Cancel Job, Download Project, Download Report

**StatusBadge Component**
Color-coded pill for each job status — indigo for active stages, green for completed, red for failed.

---

## 11. Directory Structure

```
R:\final year project\Claude\
│
├── README.md                          ← this file
├── CLAUDE.md                          ← project specification
│
├── backend/
│   ├── main.py                        ← FastAPI app + CORS
│   ├── requirements.txt               ← Python dependencies
│   ├── .env                           ← GROQ_API_KEY
│   │
│   ├── api/
│   │   └── routes/
│   │       ├── upload.py              ← POST /upload-*
│   │       └── jobs.py                ← GET/POST /job/*
│   │
│   ├── models/
│   │   └── job.py                     ← Job, Metrics, ScanResult, ToolProfile,
│   │                                    SecurityReport, ReadinessReport, JobStatus
│   │
│   ├── services/
│   │   ├── workspace.py               ← path helpers, log helpers
│   │   ├── ingestion.py               ← Phase 2: folder/zip/git ingestion
│   │   ├── scanner.py                 ← Phase 3: language + architecture scan
│   │   ├── tool_detector.py           ← Phase 4: test/coverage/build tool detection
│   │   ├── executor.py                ← Phase 5: Docker test execution + parsing
│   │   ├── ai_test_generator.py       ← Phase 6: Groq test case generation
│   │   ├── improver.py                ← Phase 7: iterative improvement loop
│   │   ├── security_analyzer.py       ← Phase 8: AI security vulnerability scan
│   │   ├── readiness_checker.py       ← Phase 9: deployment readiness evaluation
│   │   └── reporter.py                ← Phase 10: PDF + ZIP report generation
│   │
│   └── workspace/                     ← auto-created per job
│       └── {job_id}/
│           ├── input/
│           ├── extracted_project/
│           ├── iterations/
│           ├── final_project/
│           ├── reports/
│           └── logs/pipeline.log
│
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── tailwind.config.js
│   └── src/
│       ├── App.jsx                    ← React Router setup
│       ├── main.jsx                   ← entry point
│       ├── index.css                  ← Tailwind base
│       ├── pages/
│       │   ├── UploadPage.jsx         ← 3-tab upload interface
│       │   └── DashboardPage.jsx      ← live metrics + logs
│       ├── components/
│       │   ├── UploadForm.jsx         ← folder/zip/repo forms
│       │   └── StatusBadge.jsx        ← colored status pill
│       └── services/
│           └── api.js                 ← axios API wrapper
│
└── docker/
    ├── python-runner/Dockerfile       ← python:3.12-slim + pytest + coverage
    ├── java-runner/Dockerfile         ← eclipse-temurin:21-jdk + maven
    ├── node-runner/Dockerfile         ← node:20-alpine
    └── c-runner/Dockerfile            ← gcc:latest + make + cmake + lcov
```

---

## 12. Setup and Running

### Prerequisites
- Python 3.11+
- Node.js 18+
- Docker Desktop (running)
- Groq API key — get one free at [console.groq.com](https://console.groq.com)

### Backend Setup

```bash
cd "R:/final year project/Claude/backend"

# Install dependencies
pip install -r requirements.txt

# Configure API key
# Edit backend/.env and set your GROQ_API_KEY

# Start server
uvicorn main:app --reload
# → API available at http://localhost:8000
# → Docs at http://localhost:8000/docs
```

### Frontend Setup

```bash
cd "R:/final year project/Claude/frontend"

# Install dependencies
npm install

# Start dev server
npm run dev
# → UI available at http://localhost:5173
```

### Verify Setup

```bash
# Check health endpoint
curl http://localhost:8000/health
# Expected: {"status":"ok","groq_configured":true}
```

### Backend `.env` File

```env
GROQ_API_KEY=gsk_your_actual_key_here
```

---

## 13. Quality Thresholds

| Metric         | Target      | Description                              |
|----------------|-------------|------------------------------------------|
| Code Coverage  | ≥ 95%       | Lines/branches covered by tests          |
| Failure Rate   | ≤ 5%        | Percentage of test cases that fail       |
| Max Iterations | 3           | Improvement loop hard limit              |

### Improvement Score Weighting

```
Improvement% = (coverage_delta  × 0.40)
             + (pass_rate_delta × 0.35)
             + (failure_delta   × 0.25)
```

Where each delta is the gain from baseline to current iteration.

---

## 14. Security Design

### Container Isolation
- Each job runs in a fresh, ephemeral container (`--rm`)
- Memory and CPU limits enforced (`--memory 1g`, `--cpus 2`)
- Only the project workspace is mounted — no access to host filesystem

### Input Validation
- **Path traversal protection** in ZIP extraction — all member paths validated against resolved destination
- **Git clone** uses `depth=1` and strips `.git/` directory
- File uploads restricted to workspace — never written outside `workspace/{job_id}/`

### API Security
- CORS restricted to `localhost:5173` and `localhost:8000`
- No public endpoints expose raw file system paths

---

## 15. Output Package

When a job completes, users can download a ZIP containing:

```
final_project/
├── improved_source_code/     ← full improved project (all fixes applied)
├── generated_tests/          ← AI-generated test files only
├── reports/
│   ├── security_report.json  ← structured security findings
│   ├── readiness_report.json ← deployment readiness checks
│   └── autonova_report.pdf   ← professional PDF summary report
└── logs/
    └── pipeline.log          ← complete timestamped execution log
```

### PDF Report Contents
1. **Cover page** — 8 metric boxes (coverage, pass rate, failure rate, improvement, security issues, readiness score, iterations, total tests)
2. **Project Overview** — input type, languages, frameworks, build system, file count, dependencies
3. **Test Metrics** — final pass/fail counts, coverage, improvement percentage
4. **Improvement Loop History** — table of all iterations with metrics
5. **Security Analysis** — risk level, summary, color-coded issue table
6. **Deployment Readiness** — checklist with pass/fail per criterion and scores
7. **Recommendations** — prioritized action items generated from findings

---

## Development Notes

- **In-memory job store** — jobs are lost on backend restart (no database yet)
- **Single worker** — Uvicorn runs single-threaded; background tasks share the event loop
- **Windows subprocess** — all Docker calls use `asyncio.to_thread(subprocess.run)` to avoid `NotImplementedError` from `asyncio.create_subprocess_exec` under Windows ProactorEventLoop
- **Circular imports** — broken by lazy imports inside function bodies for services that chain into each other
- **ASCII logs** — all log messages use ASCII-only characters for Windows cp1252 terminal compatibility

---

*AUTONOVA — Autonomous AI Software Quality Improvement Platform*
*Final Year Project | Built with FastAPI, React, Groq LLM, Docker*
