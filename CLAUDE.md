# CLAUDE.md — Autonova AI Code Intelligence Platform

## 1. Project Overview

**Autonova** is an AI-driven code analysis and autonomous improvement system that analyzes full software repositories, generates semantic intent for functions, compares intended behavior with actual implementation, generates test suites, executes tests in isolated environments, fixes code defects, and produces deployment readiness reports.

The platform operates on entire projects rather than individual files and supports multi-language repositories. Autonova combines AST-based static analysis with LLM-driven reasoning to perform semantic code intelligence.

Supported languages:
- Python
- Java
- C
- JavaScript

Quality targets:
- Code Coverage ≥ 95%
- Failure Rate ≤ 5%

---

# 2. Core Concept

Autonova separates **developer intent** from **actual code behavior**.

Every function has two representations:

Intent → what the developer intended  
Behavior → what the implementation actually performs

Intent is derived from:
- function names
- parameter names
- comments
- docstrings

Behavior is extracted from:
- AST parsing
- control flow
- operators
- return logic

Example:

```python
def add(a,b):
    # returns sum
    return a-b
```

Intent → addition  
Actual behavior → subtraction  

Autonova detects this mismatch and corrects it.

---

# 3. System Architecture

```
User Upload
   ↓
Project Ingestion
   ↓
Code Analysis Engine
   ↓
Intent Intelligence Engine
   ↓
Behavior Extraction Engine
   ↓
Intent Comparison Engine
   ↓
Test Generation Engine
   ↓
Execution Sandbox
   ↓
Autonomous Improvement Engine
   ↓
Security Analysis Engine
   ↓
Deployment Readiness Engine
   ↓
Reporting Engine
```

---

# 4. Technology Stack

| Layer | Technology |
|------|-----------|
Frontend | React, Tailwind, ShadCN UI
Backend | FastAPI
Execution | Docker containers
Database | SQLite / PostgreSQL
AI Models | Llama 3.3, Qwen 3, Claude Sonnet, Kimi
Analysis Tools | AST parsers, static analyzers

---

# 5. Workspace Structure

Each uploaded project is processed inside an isolated workspace.

```
workspace/
input_project/
ast_cache/
metadata_registry/
intent_registry/
behavior_registry/
mismatch_registry/
generated_tests/
execution_results/
improvement_iterations/
reports/
final_project/
logs/
```

---

# 6. Backend Project Structure

```
autonova/

ai-engine/
  llm_client.py
  model_router.py
  prompt_templates.py

analyzer/
  language_detector.py
  ast_parser.py
  static_analyzer.py
  security_scanner.py

intent_engine/
  intent_generator.py
  intent_registry.py

behavior_engine/
  behavior_extractor.py
  behavior_registry.py

comparison_engine/
  intent_behavior_comparator.py
  mismatch_registry.py

test_engine/
  test_generator.py
  test_mapper.py
  test_runner.py

improvement_engine/
  bug_locator.py
  code_refactor_agent.py
  improvement_loop.py

deployment_engine/
  readiness_evaluator.py
  deployment_scorer.py

reporting_engine/
  report_generator.py
  documentation_generator.py

backend/
  api/
  services/
  database/
  main.py
```

---

# 7. Execution Phases

Autonova runs using a strict phase-based pipeline.

```
Phase 1 → Project Upload
Phase 2 → Code Analysis
Phase 3 → Intent Generation
Phase 4 → Behavior Extraction
Phase 5 → Intent Comparison
Phase 6 → Test Generation
Phase 7 → Test Execution
Phase 8 → Autonomous Improvement Loop
Phase 9 → Security Analysis
Phase 10 → Deployment Readiness
Phase 11 → Documentation Generation
Phase 12 → Final Report
Phase 13 → Artifact Packaging
```

---

# 8. Phase 1 — Project Upload

Purpose:
Initialize workspace and register the project.

Command:

```
python backend/services/project_ingestion.py --input project.zip
```

Operations:
- unzip project
- detect languages
- create workspace directories
- register project metadata

Output:

```
workspace/input_project/
project_metadata.json
language_map.json
```

Project Status:

```
UPLOADED
```

---

# 9. Phase 2 — Code Analysis

Purpose:
Perform structural analysis of all source files.

Command:

```
python analyzer/run_analysis.py workspace/input_project
```

Operations:
- detect file language
- parse AST
- extract functions and classes
- detect dependencies
- compute complexity
- run static analyzers
- run security scanner

Outputs:

```
metadata_registry/functions.json
metadata_registry/classes.json
analysis_results.json
security_scan.json
```

Project Status:

```
ANALYZING
```

---

# 10. Phase 3 — Intent Generation

Purpose:
Generate semantic intent for functions.

Optimization rule:

1 LLM call per file (not per function).

Command:

```
python intent_engine/intent_generator.py metadata_registry/functions.json
```

LLM Model:

```
Llama 3.3 70B
```

Output format:

```
{
function_id,
purpose,
inputs,
outputs,
edge_cases,
side_effects,
failure_conditions,
test_focus
}
```

Stored in:

```
intent_registry/intents.json
```

Project Status:

```
INTENT_GENERATED
```

---

# 11. Phase 4 — Behavior Extraction

Purpose:
Determine the actual behavior of code.

Command:

```
python behavior_engine/behavior_extractor.py metadata_registry/functions.json
```

Extracted features:

- operators
- return statements
- control flow
- dependency calls

Output:

```
behavior_registry/behaviors.json
```

Project Status:

```
BEHAVIOR_ANALYZED
```

---

# 12. Phase 5 — Intent vs Behavior Comparison

Purpose:
Detect logical mismatches.

Command:

```
python comparison_engine/compare_intent_behavior.py
```

Output structure:

```
{
function_id,
comparison_status,
mismatch_type,
severity,
explanation,
suggested_fix
}
```

Saved in:

```
mismatch_registry/mismatches.json
```

Project Status:

```
LOGIC_ANALYZED
```

---

# 13. Phase 6 — Test Generation

Purpose:
Generate unit tests per function.

Command:

```
python test_engine/test_generator.py intent_registry/intents.json
```

LLM Model:

```
Qwen 3 32B
```

Test categories:

- normal cases
- edge cases
- failure cases
- logic validation

Outputs:

```
generated_tests/
test_files/
test_mapping.json
```

Project Status:

```
TEST_GENERATED
```

---

# 14. Phase 7 — Test Execution

Purpose:
Execute tests in isolated environment.

Command:

```
python test_engine/test_runner.py generated_tests/
```

Framework mapping:

```
Python → pytest
Java → junit
C → gcc harness
JavaScript → jest
```

Output:

```
execution_results/test_report.json
execution_results/coverage_report.json
```

Project Status:

```
TEST_EXECUTED
```

---

# 15. Phase 8 — Autonomous Improvement Loop

If:

```
coverage < 95%
or
failure_rate > 5%
```

System enters improvement loop.

Command:

```
python improvement_engine/improvement_loop.py
```

Loop operations:

1 analyze failing tests  
2 identify faulty functions  
3 generate fix suggestions  
4 refactor code  
5 regenerate tests  
6 rerun tests  

Iterations stored in:

```
improvement_iterations/
iteration_logs.json
```

Loop exit condition:

```
coverage ≥ 95%
failure_rate ≤ 5%
```

---

# 16. Phase 9 — Security Analysis

Command:

```
python analyzer/security_scanner.py
```

Checks:

- injection risks
- unsafe file operations
- dependency vulnerabilities
- command execution
- memory risks (C)

Output:

```
reports/security_report.json
```

---

# 17. Phase 10 — Deployment Readiness

Command:

```
python deployment_engine/readiness_evaluator.py
```

Evaluation factors:

- coverage
- security issues
- dependency health
- code quality
- documentation completeness
- build success

Output:

```
reports/deployment_readiness.json
```

---

# 18. Phase 11 — Documentation Generation

Command:

```
python reporting_engine/documentation_generator.py
```

Generated docs:

- project overview
- module documentation
- function documentation
- test documentation
- iteration summary

Output:

```
reports/project_documentation.md
```

---

# 19. Phase 12 — Final Report

Command:

```
python reporting_engine/report_generator.py
```

Generated reports:

```
coverage_report
failure_analysis
security_summary
improvement_history
deployment_score
```

Output:

```
reports/final_report.json
reports/final_report.pdf
```

---

# 20. Phase 13 — Final Artifact Package

Command:

```
python backend/services/package_artifacts.py
```

Generated package:

```
final_project/
generated_tests/
coverage_reports/
security_reports/
deployment_report/
documentation/
intent_registry/
behavior_registry/
logs/
```

Downloadable artifact:

```
autonova_output.zip
```

---

# 21. Dashboard Metrics

Displayed metrics:

```
code coverage
failure rate
pass rate
improvement percentage
security issues
deployment score
iteration count
functions detected
functions tested
functions improved
```

---

# 22. Function Intelligence View

For each function:

```
function name
intent description
actual behavior
mismatch status
generated tests
coverage contribution
fix history
```

---

# 23. AI Model Responsibilities

| Model | Role |
|------|------|
Llama 3.3 70B | intent generation
Gemini 2.5 flash| test generation + code refactoring
Kimi K2 | documentation generation

---

# 24. Security & Reliability

Safety rules:

```
sandboxed code execution
container isolation
no host filesystem modification
path traversal protection
safe runtime limits
```

Logging includes:

```
analysis logs
intent logs
behavior logs
comparison logs
test execution logs
iteration logs
security logs
```

---

# 25. Final Outcome

Autonova becomes a fully autonomous software improvement system capable of:

- understanding full repositories
- generating semantic function intent
- extracting actual code behavior
- detecting logic mismatches
- generating and executing tests
- automatically fixing bugs
- improving software iteratively
- validating deployment readiness
- producing professional reports
