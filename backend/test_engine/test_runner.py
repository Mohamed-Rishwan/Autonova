"""
Phase 7 - Test Execution (test_engine/test_runner.py)

Executes tests in isolated Docker containers.
  - Framework mapping: Python->pytest, Java->junit, C->gcc harness, JavaScript->jest
  - Detects tools per language (test framework, coverage tool, build tool,
    test/coverage/build commands, Docker image)
  - Builds Docker container, mounts workspace, runs tests
  - Parses output for passed/failed counts and coverage %
  - Saves to execution_results/test_report.json and coverage_report.json
  - Gracefully handles missing Docker (skips with warning)

On success:
  if coverage < 95% or failure_rate > 5% -> IMPROVING,
    chains to improvement_engine.improvement_loop.run_improvement_loop
  otherwise -> SECURITY_ANALYSIS,
    chains to analyzer.security_scanner.run_security_analysis
"""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple

from models.job import get_job, update_job, JobStatus, LanguageTools
from services.workspace import (
    get_extracted_path,
    get_execution_results_path,
    get_workspace_path,
    append_log,
)
from test_engine.docker_executor import (
    _docker_available,
    _resolve_image,
    _run_docker,
    _run_local,
    _build_command,
    _parse_output,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

COVERAGE_TARGET = 95.0
FAILURE_RATE_TARGET = 5.0

# Framework mapping per language
FRAMEWORK_MAP = {
    "Python":     "pytest",
    "Java":       "junit",
    "JavaScript": "jest",
    "TypeScript": "jest",
    "C":          "gcc_harness",
}

# Tool profiles per language (defaults)
TOOL_DEFAULTS = {
    "Python": {
        "test_framework": "pytest",
        "coverage_tool": "coverage",
        "build_tool": "pip",
        "test_command": "python -m pytest --tb=short -q",
        "coverage_command": "python -m coverage run -m pytest --tb=short -q; python -m coverage report",
        "build_command": "pip install -r requirements.txt",
        "docker_image": "autonova-python-runner",
    },
    "Java": {
        "test_framework": "junit",
        "coverage_tool": "jacoco",
        "build_tool": "maven",
        "test_command": "mvn test -q 2>&1 || mvn test 2>&1",
        "coverage_command": "mvn test -q 2>&1 || mvn test 2>&1",
        "build_command": "mvn compile -q 2>/dev/null || true",
        "docker_image": "autonova-java-runner",
    },
    "JavaScript": {
        "test_framework": "jest",
        "coverage_tool": "jest",
        "build_tool": "npm",
        "test_command": "npx jest --passWithNoTests --forceExit",
        "coverage_command": "npx jest --passWithNoTests --coverage --forceExit",
        "build_command": "npm install",
        "docker_image": "autonova-node-runner",
    },
    "TypeScript": {
        "test_framework": "jest",
        "coverage_tool": "jest",
        "build_tool": "npm",
        "test_command": "npx jest --passWithNoTests --forceExit",
        "coverage_command": "npx jest --passWithNoTests --coverage --forceExit",
        "build_command": "npm install",
        "docker_image": "autonova-node-runner",
    },
    "C": {
        "test_framework": "gcc_harness",
        "coverage_tool": "gcov",
        "build_tool": "gcc",
        # Compile and run every test_*.c with all source .c files linked.
        # Excludes test files from the source list to avoid duplicate main().
        "test_command": "src_files=$(ls *.c 2>/dev/null | grep -v 'test_'); for f in test_*.c; do [ -f \"$f\" ] && gcc \"$f\" $src_files -o \"${f%.c}\" -lm 2>&1 && ./\"${f%.c}\" 2>&1 && rm -f \"${f%.c}\"; done; true",
        "coverage_command": "src_files=$(ls *.c 2>/dev/null | grep -v 'test_'); for f in test_*.c; do [ -f \"$f\" ] && gcc --coverage \"$f\" $src_files -o \"${f%.c}\" -lm 2>&1 && ./\"${f%.c}\" 2>&1 && rm -f \"${f%.c}\"; done; (ls *.gcda >/dev/null 2>&1 && gcov -r *.c 2>&1) || true",
        "build_command": "",
        "docker_image": "autonova-c-runner",
    },
}


_SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}


def _iter_files_safe(root: Path):
    """Safely iterate files under root, skipping _SKIP_DIRS."""
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fname in filenames:
            try:
                yield Path(dirpath) / fname
            except Exception:
                continue


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).strftime("[%H:%M:%S UTC]")


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, f"{_ts()} {msg}")


def _save_test_report(job_id: str, data: dict) -> None:
    """Save test_report.json to execution_results/."""
    out_dir = get_execution_results_path(job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "test_report.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _log(job_id, f"[RUNNER] Saved: {path.name}")


def _save_coverage_report(job_id: str, data: dict) -> None:
    """Save coverage_report.json to execution_results/."""
    out_dir = get_execution_results_path(job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "coverage_report.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _log(job_id, f"[RUNNER] Saved: {path.name}")


# ---------------------------------------------------------------------------
# Per-language project setup helpers
# ---------------------------------------------------------------------------

def _setup_python_project(workspace: Path, job_id: str) -> None:
    """
    Ensure Python subdirectories containing source files have __init__.py
    so they can be imported as packages inside Docker (e.g. md/calculator.py
    becomes importable as 'from md.calculator import ...').
    """
    for py_file in _iter_files_safe(workspace):
        if py_file.suffix != ".py":
            continue
        subdir = py_file.parent
        if subdir == workspace:
            continue  # root dir — no __init__.py needed
        init = subdir / "__init__.py"
        if not init.exists():
            try:
                init.write_text("", encoding="utf-8")
                append_log(job_id, f"[SETUP] Created {init.relative_to(workspace)} for Python package import")
            except (OSError, PermissionError):
                pass


def _dedup_java_methods(code: str) -> str:
    """Remove duplicate Java method definitions (same name), keeping first occurrence."""
    seen: set = set()
    result = []
    lines = code.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'\s*(?:public\s+|private\s+)?void\s+(\w+)\s*\(', line)
        if m:
            method_name = m.group(1)
            if method_name in seen and method_name != 'main':
                depth = 0
                started = False
                while i < len(lines):
                    depth += lines[i].count('{') - lines[i].count('}')
                    if '{' in lines[i]:
                        started = True
                    i += 1
                    if started and depth <= 0:
                        break
                continue
            seen.add(method_name)
        result.append(line)
        i += 1
    return '\n'.join(result)


def _setup_java_project(workspace: Path, job_id: str) -> str:
    """
    Ensure workspace has Maven structure for Java testing.
    Returns the detected package name (or empty string).
    """
    # Detect package from existing source files
    package_name = ""
    for jf in _iter_files_safe(workspace):
        if jf.suffix != ".java" or "test" in jf.name.lower():
            continue
        try:
            content = jf.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^\s*package\s+([\w.]+)\s*;", content, re.MULTILINE)
            if m:
                package_name = m.group(1)
                break
        except Exception:
            pass

    # Auto-generate pom.xml if missing
    pom = workspace / "pom.xml"
    if not pom.exists():
        group_id = package_name or "com.autonova"
        pom.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>
    <groupId>{group_id}</groupId>
    <artifactId>autonova-project</artifactId>
    <version>1.0-SNAPSHOT</version>
    <properties>
        <maven.compiler.source>11</maven.compiler.source>
        <maven.compiler.target>11</maven.compiler.target>
        <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
    </properties>
    <dependencies>
        <dependency>
            <groupId>org.junit.jupiter</groupId>
            <artifactId>junit-jupiter</artifactId>
            <version>5.10.0</version>
            <scope>test</scope>
        </dependency>
    </dependencies>
    <build>
        <plugins>
            <plugin>
                <groupId>org.apache.maven.plugins</groupId>
                <artifactId>maven-surefire-plugin</artifactId>
                <version>3.1.2</version>
            </plugin>
        </plugins>
    </build>
</project>
""", encoding="utf-8")
        append_log(job_id, f"[SETUP] Auto-generated pom.xml for Java project")

    # Move source .java files into Maven structure if not already there
    src_main = workspace / "src" / "main" / "java"
    src_test = workspace / "src" / "test" / "java"
    src_main.mkdir(parents=True, exist_ok=True)
    src_test.mkdir(parents=True, exist_ok=True)

    # Copy ALL non-test .java source files to src/main/java/ (search recursively)
    # Place files in the correct package subdirectory if they have a package declaration
    for jf in list(_iter_files_safe(workspace)):
        if jf.suffix != ".java":
            continue
        # Skip files already inside Maven structure or test/generated files
        try:
            jf.relative_to(src_main)
            continue  # already in src/main/java
        except ValueError:
            pass
        try:
            jf.relative_to(src_test)
            continue  # already in src/test/java
        except ValueError:
            pass
        if "test" in jf.name.lower() or "Generated" in jf.name:
            continue

        # Detect package declaration in the file to determine subdirectory
        try:
            file_content = jf.read_text(encoding="utf-8", errors="ignore")
            pkg_match = re.search(r"^\s*package\s+([\w.]+)\s*;", file_content, re.MULTILINE)
            if pkg_match:
                pkg_path = pkg_match.group(1).replace(".", "/")
                dest_dir = src_main / pkg_path
            else:
                dest_dir = src_main
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / jf.name
            if not dest.exists():
                dest.write_text(file_content, encoding="utf-8")
                append_log(job_id, f"[SETUP] Copied {jf.name} -> src/main/java/{pkg_path + '/' if pkg_match else ''}")
        except (OSError, PermissionError):
            pass

    # Move or copy GeneratedTest.java to src/test/java
    gen_test = workspace / "src" / "test" / "java" / "GeneratedTest.java"
    root_test = workspace / "GeneratedTest.java"

    # Collect user class names from source files for import generation
    user_imports = []
    for jf in _iter_files_safe(workspace):
        if jf.suffix != ".java" or "test" in jf.name.lower() or "Generated" in jf.name:
            continue
        try:
            jf_content = jf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"public\s+(?:class|interface|enum)\s+(\w+)", jf_content):
                cls = m.group(1)
                if package_name:
                    user_imports.append(f"import {package_name}.{cls};")
                # else default package — no import needed
        except Exception:
            pass

    if root_test.exists() and not gen_test.exists():
        content = root_test.read_text(encoding="utf-8", errors="ignore")
        # Deduplicate any duplicate @Test method names before placing file
        content = _dedup_java_methods(content)
        # Add package declaration if missing
        if package_name and not content.startswith("package "):
            content = f"package {package_name};\n\n" + content
        # Inject user class imports after package line and before class declaration
        if user_imports:
            import_block = "\n".join(set(user_imports)) + "\n"
            lines = content.splitlines()
            last_import_idx = -1
            for i, line in enumerate(lines):
                if line.startswith("import "):
                    last_import_idx = i
            if last_import_idx >= 0:
                lines.insert(last_import_idx + 1, import_block)
                content = "\n".join(lines)
            else:
                content = content.replace("public class GeneratedTest", import_block + "public class GeneratedTest", 1)
        gen_test.write_text(content, encoding="utf-8")
        append_log(job_id, f"[SETUP] Placed GeneratedTest.java in src/test/java/ with {len(user_imports)} class imports")
    elif gen_test.exists():
        # Deduplicate on re-runs (improvement loop may regenerate with duplicates)
        content = gen_test.read_text(encoding="utf-8", errors="ignore")
        deduped = _dedup_java_methods(content)
        if deduped != content:
            gen_test.write_text(deduped, encoding="utf-8")
            append_log(job_id, f"[SETUP] Deduplicated duplicate Java @Test methods in GeneratedTest.java")

    return package_name


def _setup_c_project(workspace: Path, job_id: str) -> None:
    """
    Pre-process C source files before compilation.
    Replaces the removed-in-C11 gets() with fgets() so gcc doesn't abort with
    'implicit declaration of function gets'.
    """
    for c_file in _iter_files_safe(workspace):
        if c_file.suffix not in (".c", ".h"):
            continue
        try:
            content = c_file.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if "gets(" not in content:
            continue
        # Replace gets(buf) → fgets(buf, sizeof(buf), stdin)
        fixed = re.sub(
            r'\bgets\s*\(\s*(\w+)\s*\)',
            r'fgets(\1, sizeof(\1), stdin)',
            content,
        )
        if fixed != content:
            c_file.write_text(fixed, encoding="utf-8")
            append_log(job_id, f"[SETUP] Replaced gets() with fgets() in {c_file.name}")


def _inject_js_exports(workspace: Path, job_id: str) -> None:
    """
    For browser-style JS source files that lack any exports, append a conditional
    module.exports so Jest can require() them without getting an empty object.
    The conditional guard keeps the file safe in browser environments too.
    """
    for js_file in _iter_files_safe(workspace):
        if js_file.suffix != ".js":
            continue
        if js_file.name in ("babel.config.js", "jest.config.js"):
            continue
        name_lower = js_file.name.lower()
        if "test" in name_lower or "spec" in name_lower:
            continue
        try:
            content = js_file.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        # Skip files that already export something
        if "module.exports" in content or re.search(r"\bexport\s+", content):
            continue
        # Collect top-level named function declarations
        fn_names = re.findall(r"^(?:async\s+)?function\s+(\w+)\s*\(", content, re.MULTILINE)
        # Collect top-level arrow/function expressions: const foo = ...
        var_fns = re.findall(
            r"^(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function|\(|[\w])",
            content, re.MULTILINE,
        )
        all_names = list(dict.fromkeys(fn_names + var_fns))
        if not all_names:
            continue
        exports_line = (
            "\n// Auto-injected by Autonova for Jest compatibility\n"
            f"if (typeof module !== 'undefined') {{ "
            f"module.exports = {{ {', '.join(all_names)} }}; }}\n"
        )
        js_file.write_text(content + exports_line, encoding="utf-8")
        append_log(job_id, f"[SETUP] Injected module.exports into {js_file.name}: {', '.join(all_names)}")


def _setup_js_project(workspace: Path, job_id: str, lang: str = "JavaScript") -> str:
    """
    Ensure workspace has package.json with Jest for JavaScript/TypeScript testing.
    Returns 'esm' or 'commonjs'.
    """
    import json as _json

    is_ts = lang == "TypeScript"

    # Detect module system — scan .js, .ts, .tsx, .mjs source files
    module_type = "esm" if is_ts else "commonjs"
    if not is_ts:
        js_exts = {".js", ".mjs"}
        for jf in _iter_files_safe(workspace):
            if jf.suffix not in js_exts or "test" in jf.name.lower():
                continue
            try:
                content = jf.read_text(encoding="utf-8", errors="ignore")[:2000]
                if re.search(r"\bimport\b.*\bfrom\b|\bexport\s+(default|const|function|class)\b", content):
                    module_type = "esm"
                    break
            except Exception:
                pass

    required_deps = {
        "jest": "^29.0.0",
        "jest-environment-jsdom": "^29.0.0",
        "@types/jest": "^29.0.0",
        "babel-jest": "^29.0.0",
        "@babel/core": "^7.0.0",
        "@babel/preset-env": "^7.0.0",
    }
    if is_ts:
        # TypeScript tests require preset-typescript so babel can strip TS syntax
        required_deps["@babel/preset-typescript"] = "^7.0.0"
        required_deps["typescript"] = "^5.0.0"

    # Check / update existing package.json
    pkg_json = workspace / "package.json"
    if pkg_json.exists():
        try:
            pkg = _json.loads(pkg_json.read_text(encoding="utf-8"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            added = []
            for dep, ver in required_deps.items():
                if dep not in deps:
                    pkg.setdefault("devDependencies", {})[dep] = ver
                    added.append(dep)
            if added:
                pkg_json.write_text(_json.dumps(pkg, indent=2), encoding="utf-8")
                append_log(job_id, f"[SETUP] Added to package.json: {', '.join(added)}")
        except Exception:
            pass
    else:
        # Create fresh package.json
        pkg = {
            "name": "autonova-project",
            "version": "1.0.0",
            "scripts": {"test": "jest"},
            "devDependencies": required_deps,
        }
        if module_type == "esm":
            pkg["type"] = "module"
        pkg_json.write_text(_json.dumps(pkg, indent=2), encoding="utf-8")
        append_log(job_id, f"[SETUP] Auto-generated package.json with Jest{' + TypeScript' if is_ts else ''}{' (ESM)' if module_type == 'esm' else ''}")

    # babel.config.js — always write/overwrite so presets match the language
    babel_cfg = workspace / "babel.config.js"
    if is_ts:
        babel_content = (
            'module.exports = {\n'
            '  presets: [\n'
            '    ["@babel/preset-env", { targets: { node: "current" } }],\n'
            '    "@babel/preset-typescript",\n'
            '  ],\n'
            '};\n'
        )
    else:
        babel_content = (
            'module.exports = {\n'
            '  presets: [["@babel/preset-env", { targets: { node: "current" } }]],\n'
            '};\n'
        )
    babel_cfg.write_text(babel_content, encoding="utf-8")

    # jest.config.js — include transform so .ts files go through babel-jest
    jest_cfg = workspace / "jest.config.js"
    jest_content = (
        'module.exports = {\n'
        '  testMatch: ["**/*.test.js", "**/*.test.ts"],\n'
        '  testEnvironment: "jsdom",\n'
        '  transform: { "^.+\\\\.(js|jsx|ts|tsx)$": "babel-jest" },\n'
        + ('  transformIgnorePatterns: [],\n' if module_type == 'esm' else '')
        + '};\n'
    )
    jest_cfg.write_text(jest_content, encoding="utf-8")
    append_log(job_id, f"[SETUP] Wrote babel.config.js and jest.config.js for {lang}")

    # Inject module.exports into browser-style source files so Jest can import them
    _inject_js_exports(workspace, job_id)

    return module_type


# ---------------------------------------------------------------------------
# Test execution helper
# ---------------------------------------------------------------------------

async def _execute_tests(
    job_id: str,
    lt: LanguageTools,
    image: str,
    workspace: Path,
    use_docker: bool = True,
) -> Tuple[int, int, float, bool, str]:
    """
    Run the full test suite in Docker or locally.
    Returns (passed, failed, coverage, build_ok, raw_output).
    """
    command = _build_command(lt, workspace=workspace)
    if use_docker:
        returncode, output = await _run_docker(image, workspace, command, job_id)
    else:
        returncode, output = await _run_local(workspace, command, job_id)
    passed, failed, coverage, build_ok = _parse_output(lt.language, output, workspace)
    return passed, failed, coverage, build_ok, output


# ---------------------------------------------------------------------------
# Pipeline transition helpers
# ---------------------------------------------------------------------------

async def _advance_to_improving(job_id: str) -> None:
    """Advance to improvement loop when thresholds not met."""
    job = get_job(job_id)
    if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
        _log(job_id, "[RUNNER] Handoff -> Phase 8 (Improvement Loop)")
        from improvement_engine.improvement_loop import run_improvement_loop  # lazy
        await run_improvement_loop(job_id)


async def _advance_to_security(job_id: str) -> None:
    """Advance to security analysis when thresholds are met."""
    job = get_job(job_id)
    if job and job.status not in (JobStatus.CANCELLED, JobStatus.FAILED):
        _log(job_id, "[RUNNER] Handoff -> Phase 9 (Security Analysis)")
        from analyzer.security_scanner import run_security_analysis  # lazy
        await run_security_analysis(job_id)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def run_test_execution(job_id: str) -> None:
    """
    Phase 7 entry point. Called after test generation.
    Executes tests in isolated Docker containers.

    On success:
      if coverage < 95% or failure_rate > 5%:
        -> IMPROVING, chains to improvement_engine.improvement_loop
      otherwise:
        -> SECURITY_ANALYSIS, chains to analyzer.security_scanner
    """
    job = get_job(job_id)
    if not job:
        return

    # Set Phase 7 status
    job.status = JobStatus.TEST_EXECUTED
    job.current_stage = "test_executed"
    update_job(job)
    _log(job_id, "[RUNNER] Test execution started...")

    # ---- Check Docker availability ----
    use_docker = await _docker_available()
    if not use_docker:
        _log(job_id, "[RUNNER] Docker not available. Falling back to local execution.")

    # ---- Get tool profile ----
    if not job.tool_profile or not job.tool_profile.languages:
        _log(job_id, "[RUNNER] No tool profile. Using defaults.")
        lang = job.languages[0] if job.languages else "Python"
        defaults = TOOL_DEFAULTS.get(lang, TOOL_DEFAULTS["Python"])
        lt = LanguageTools(
            language=lang,
            test_framework=defaults["test_framework"],
            coverage_tool=defaults["coverage_tool"],
            build_tool=defaults["build_tool"],
            test_command=defaults["test_command"],
            coverage_command=defaults["coverage_command"],
            build_command=defaults["build_command"],
        )
        docker_image = defaults["docker_image"]
    else:
        profile = job.tool_profile
        lt = next(
            (l for l in profile.languages if l.language == profile.primary_language),
            profile.languages[0],
        )
        lang = lt.language
        docker_image = profile.docker_image or TOOL_DEFAULTS.get(lang, {}).get("docker_image", "autonova-python-runner")

    workspace = get_extracted_path(job_id)

    _log(job_id, f"[RUNNER] Language: {lang} | Framework: {FRAMEWORK_MAP.get(lang, 'unknown')}")

    # ---- Run tests for all detected languages ----
    all_languages = job.languages if job.languages else [lang]
    total_passed = 0
    total_failed = 0
    all_coverage = []
    all_build_ok = True
    all_output_parts = []

    for run_lang in all_languages:
        defaults = TOOL_DEFAULTS.get(run_lang, TOOL_DEFAULTS["Python"])
        run_lt = LanguageTools(
            language=run_lang,
            test_framework=defaults["test_framework"],
            coverage_tool=defaults["coverage_tool"],
            build_tool=defaults["build_tool"],
            test_command=defaults["test_command"],
            coverage_command=defaults["coverage_command"],
            build_command=defaults["build_command"],
        )
        run_image = defaults["docker_image"]

        # Per-language setup
        if run_lang == "Python":
            _log(job_id, f"[DEPENDENCY] [{run_lang}] Preparing Python environment (pip install -r requirements.txt in Docker)")
            _setup_python_project(workspace, job_id)
        elif run_lang == "Java":
            _log(job_id, f"[DEPENDENCY] [{run_lang}] Preparing Java environment (mvn compile in Docker)")
            _setup_java_project(workspace, job_id)
        elif run_lang in ("JavaScript", "TypeScript"):
            _log(job_id, f"[DEPENDENCY] [{run_lang}] Preparing JS environment (npm install in Docker)")
            _setup_js_project(workspace, job_id, lang=run_lang)
        elif run_lang == "C":
            _log(job_id, f"[DEPENDENCY] [{run_lang}] C compilation ready (gcc at test time)")
            _setup_c_project(workspace, job_id)

        if use_docker:
            run_image_resolved = await _resolve_image(run_image, run_lang, job_id)
            _log(job_id, f"[RUNNER] [{run_lang}] Image: {run_image_resolved}")
        else:
            run_image_resolved = ""

        _log(job_id, f"[RUNNER] [{run_lang}] Running tests...")
        lp, lf, lcov, lbuild, lout = await _execute_tests(
            job_id, run_lt, run_image_resolved, workspace, use_docker=use_docker
        )

        # Log raw output so we can diagnose zero-result issues
        if not lout.strip():
            _log(job_id, f"[RUNNER] [{run_lang}] WARNING: Docker produced empty output")
        else:
            for line in lout.splitlines()[-8:]:
                if line.strip():
                    _log(job_id, f"[RUNNER] [{run_lang}] >> {line}")

        total_passed += lp
        total_failed += lf
        if lcov > 0:
            all_coverage.append(lcov)
        all_build_ok = all_build_ok and lbuild
        all_output_parts.append(f"=== {run_lang} ===\n{lout}")

        _log(job_id, f"[RUNNER] [{run_lang}] passed={lp}, failed={lf}, cov={lcov:.1f}%")

    # Aggregate results
    output = "\n".join(all_output_parts)
    passed = total_passed
    failed = total_failed
    coverage = sum(all_coverage) / len(all_coverage) if all_coverage else 0.0
    build_ok = all_build_ok

    total = passed + failed
    pass_rate = round((passed / total * 100) if total > 0 else 0.0, 2)
    failure_rate = round((failed / total * 100) if total > 0 else 0.0, 2)
    coverage = round(coverage, 2)

    # Stream last 40 lines of container output into logs
    for line in [l for l in output.splitlines() if l.strip()][-40:]:
        _log(job_id, f"[RUNNER] {line}")

    _log(job_id, (
        f"[RUNNER] Results: passed={passed}, failed={failed}, total={total}, "
        f"coverage={coverage:.1f}%, pass_rate={pass_rate:.1f}%, "
        f"failure_rate={failure_rate:.1f}%, build={'OK' if build_ok else 'FAIL'}"
    ))

    # ---- Save reports ----
    _save_test_report(job_id, {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "language": lang,
        "framework": FRAMEWORK_MAP.get(lang, "unknown"),
        "passed": passed,
        "failed": failed,
        "total": total,
        "pass_rate": pass_rate,
        "failure_rate": failure_rate,
        "build_ok": build_ok,
    })

    _save_coverage_report(job_id, {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "language": lang,
        "coverage_pct": coverage,
        "target_pct": COVERAGE_TARGET,
        "meets_target": coverage >= COVERAGE_TARGET,
    })

    # ---- Persist metrics ----
    job = get_job(job_id)
    if not job or job.status in (JobStatus.CANCELLED, JobStatus.FAILED):
        return

    job.metrics.total_tests = total
    job.metrics.passed_tests = passed
    job.metrics.failed_tests = failed
    job.metrics.pass_rate = pass_rate
    job.metrics.failure_rate = failure_rate
    job.metrics.coverage = coverage
    job.metrics.build_success = build_ok
    update_job(job)

    # ---- Decide next phase ----
    if coverage < COVERAGE_TARGET or failure_rate > FAILURE_RATE_TARGET:
        _log(job_id, (
            f"[RUNNER] Thresholds NOT met (cov={coverage:.1f}% < {COVERAGE_TARGET}% "
            f"or fail={failure_rate:.1f}% > {FAILURE_RATE_TARGET}%). "
            f"Entering improvement loop."
        ))
        await _advance_to_improving(job_id)
    else:
        _log(job_id, (
            f"[RUNNER] Thresholds met (cov={coverage:.1f}% >= {COVERAGE_TARGET}%, "
            f"fail={failure_rate:.1f}% <= {FAILURE_RATE_TARGET}%). "
            f"Skipping improvement loop."
        ))
        await _advance_to_security(job_id)
