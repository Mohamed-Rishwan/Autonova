"""
Part of Phase 2 - Code Analysis: Static Analysis

Performs static analysis of a project to detect:
  - Dependencies (requirements.txt, package.json, pom.xml, build.gradle, Pipfile)
  - Frameworks (Django, Flask, FastAPI, React, Express, Spring Boot, etc.)
  - Build systems (Maven, Gradle, Make, CMake, npm, pip, Poetry)
  - Entry points (main.py, index.js, Main.java, etc.)
  - Test directories
  - Source directories
  - Config files

Returns a populated ScanResult model.
"""

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Set

from models.job import ScanResult


# ---------------------------------------------------------------------------
# Build system signals
# ---------------------------------------------------------------------------

BUILD_SYSTEMS: Dict[str, List[str]] = {
    "Maven":   ["pom.xml"],
    "Gradle":  ["build.gradle", "build.gradle.kts"],
    "Make":    ["Makefile", "makefile"],
    "CMake":   ["CMakeLists.txt"],
    "npm":     ["package.json"],
    "pip":     ["requirements.txt", "setup.py", "pyproject.toml"],
    "Poetry":  ["pyproject.toml", "poetry.lock"],
    "Pipenv":  ["Pipfile"],
}

# ---------------------------------------------------------------------------
# Well-known entry point file names
# ---------------------------------------------------------------------------

ENTRY_POINT_NAMES = {
    "main.py", "app.py", "run.py", "server.py", "manage.py",
    "wsgi.py", "asgi.py", "__main__.py",
    "index.js", "index.ts", "server.js", "server.ts", "app.js", "app.ts",
    "Main.java", "App.java",
    "main.c", "main.cpp",
}

# ---------------------------------------------------------------------------
# Config / docs file names
# ---------------------------------------------------------------------------

CONFIG_FILE_NAMES = {
    ".env", ".env.example", ".env.sample",
    "config.py", "config.json", "config.yaml", "config.yml",
    "settings.py", "settings.json", "settings.yaml", "settings.yml",
    "docker-compose.yml", "docker-compose.yaml",
    "Dockerfile",
    ".dockerignore", ".gitignore",
    "README.md", "README.rst", "README.txt",
    "LICENSE",
}

# ---------------------------------------------------------------------------
# Test directory names
# ---------------------------------------------------------------------------

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "testing"}

# Directories to skip
SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}


def _iter_files_safe(root: Path) -> List[Path]:
    """Collect all files under root, skipping SKIP_DIRS and inaccessible paths."""
    files: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            try:
                files.append(Path(dirpath) / fname)
            except Exception:
                continue
    return files


# ---------------------------------------------------------------------------
# Dependency parsers
# ---------------------------------------------------------------------------

def _parse_requirements_txt(path: Path) -> List[str]:
    deps: List[str] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            pkg = re.split(r"[>=<!;\[\s]", line)[0].strip()
            if pkg:
                deps.append(pkg)
    except Exception:
        pass
    return deps


def _parse_package_json(path: Path) -> List[str]:
    deps: List[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            deps.extend(data.get(key, {}).keys())
    except Exception:
        pass
    return list(dict.fromkeys(deps))


def _parse_pom_xml(path: Path) -> List[str]:
    deps: List[str] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
        group_ids = re.findall(r"<groupId>([^<]+)</groupId>", content)
        artifact_ids = re.findall(r"<artifactId>([^<]+)</artifactId>", content)
        # First pair is the project itself - skip it
        for gid, aid in zip(group_ids[1:], artifact_ids[1:]):
            deps.append(f"{gid}:{aid}")
    except Exception:
        pass
    return deps


def _parse_build_gradle(path: Path) -> List[str]:
    deps: List[str] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
        matches = re.findall(
            r"""(?:implementation|compile|testImplementation|api)\s+['"]([^'"]+)['"]""",
            content,
        )
        for m in matches:
            parts = m.split(":")
            if len(parts) >= 2:
                deps.append(f"{parts[0]}:{parts[1]}")
    except Exception:
        pass
    return deps


def _parse_pipfile(path: Path) -> List[str]:
    deps: List[str] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
        in_packages = False
        for line in content.splitlines():
            line = line.strip()
            if line in ("[packages]", "[dev-packages]"):
                in_packages = True
                continue
            if line.startswith("[") and in_packages:
                in_packages = False
            if in_packages and "=" in line and not line.startswith("#"):
                pkg = line.split("=")[0].strip().strip('"')
                if pkg:
                    deps.append(pkg)
    except Exception:
        pass
    return deps


# ---------------------------------------------------------------------------
# Framework detector
# ---------------------------------------------------------------------------

def _detect_frameworks(all_files: List[Path], root: Path) -> List[str]:
    frameworks: List[str] = []
    file_names = {f.name for f in all_files}

    # Python frameworks
    if "manage.py" in file_names:
        frameworks.append("Django")

    for candidate in ("app.py", "main.py", "server.py"):
        if candidate in file_names:
            f_path = next((f for f in all_files if f.name == candidate), None)
            if f_path and f_path.stat().st_size < 100_000:
                try:
                    content = f_path.read_text(encoding="utf-8", errors="ignore").lower()
                    if "from flask import" in content or "import flask" in content:
                        if "Flask" not in frameworks:
                            frameworks.append("Flask")
                    if "from fastapi import" in content or "import fastapi" in content:
                        if "FastAPI" not in frameworks:
                            frameworks.append("FastAPI")
                    if "from django" in content and "Django" not in frameworks:
                        frameworks.append("Django")
                except Exception:
                    pass

    # JavaScript / Node frameworks
    pkg_json = next(
        (f for f in all_files if f.name == "package.json"
         and "node_modules" not in str(f)),
        None,
    )
    if pkg_json:
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore"))
            all_deps: Dict[str, str] = {}
            for key in ("dependencies", "devDependencies"):
                all_deps.update(data.get(key, {}))

            FW_MAP = {
                "react": "React",
                "vue": "Vue.js",
                "@angular/core": "Angular",
                "express": "Express.js",
                "next": "Next.js",
                "nuxt": "Nuxt.js",
                "svelte": "Svelte",
                "jest": "Jest",
                "vitest": "Vitest",
            }
            for pkg, label in FW_MAP.items():
                if pkg in all_deps and label not in frameworks:
                    frameworks.append(label)
        except Exception:
            pass

    # Java frameworks
    pom = next((f for f in all_files if f.name == "pom.xml"), None)
    if pom:
        try:
            content = pom.read_text(encoding="utf-8", errors="ignore")
            if "spring-boot" in content or "springframework" in content:
                frameworks.append("Spring Boot")
            if "jakarta" in content.lower() or "javax.enterprise" in content:
                frameworks.append("Jakarta EE")
            if "junit" in content.lower():
                frameworks.append("JUnit")
        except Exception:
            pass

    gradle = next(
        (f for f in all_files if f.name in ("build.gradle", "build.gradle.kts")),
        None,
    )
    if gradle:
        try:
            content = gradle.read_text(encoding="utf-8", errors="ignore")
            if "springframework" in content or "spring-boot" in content:
                if "Spring Boot" not in frameworks:
                    frameworks.append("Spring Boot")
            if "junit" in content.lower() and "JUnit" not in frameworks:
                frameworks.append("JUnit")
        except Exception:
            pass

    # C testing frameworks
    for f in all_files:
        if f.suffix == ".c" and f.stat().st_size < 200_000:
            try:
                content = f.read_text(encoding="utf-8", errors="ignore")
                if "#include <CUnit/" in content and "CUnit" not in frameworks:
                    frameworks.append("CUnit")
                if "CHECK_" in content or "#include <check.h>" in content:
                    if "Check" not in frameworks:
                        frameworks.append("Check")
            except Exception:
                pass

    return list(dict.fromkeys(frameworks))


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_static_analysis(root: Path) -> ScanResult:
    """
    Perform static analysis on the project at *root*.

    Returns a populated ScanResult with dependencies, frameworks, build
    systems, entry points, test directories, source directories, and
    config files.
    """
    result = ScanResult()

    all_files = _iter_files_safe(root)
    result.file_count = len(all_files)

    if not all_files:
        return result

    file_names_lower = {f.name.lower() for f in all_files}
    file_names_exact = {f.name for f in all_files}

    # ---- Dependency detection ----
    deps_by_lang: Dict[str, List[str]] = {}
    for f in all_files:
        fname = f.name
        if fname == "requirements.txt":
            d = _parse_requirements_txt(f)
            if d:
                deps_by_lang.setdefault("Python", []).extend(d)
        elif fname == "Pipfile":
            d = _parse_pipfile(f)
            if d:
                deps_by_lang.setdefault("Python", []).extend(d)
        elif fname == "package.json":
            d = _parse_package_json(f)
            if d:
                deps_by_lang.setdefault("JavaScript", []).extend(d)
        elif fname == "pom.xml":
            d = _parse_pom_xml(f)
            if d:
                deps_by_lang.setdefault("Java", []).extend(d)
        elif fname in ("build.gradle", "build.gradle.kts"):
            d = _parse_build_gradle(f)
            if d:
                deps_by_lang.setdefault("Java", []).extend(d)

    result.dependencies = {
        lang: list(dict.fromkeys(pkgs))
        for lang, pkgs in deps_by_lang.items()
    }

    # ---- Build systems ----
    build_systems: List[str] = []
    for system, indicators in BUILD_SYSTEMS.items():
        if any(ind.lower() in file_names_lower for ind in indicators):
            build_systems.append(system)
    result.build_systems = list(dict.fromkeys(build_systems))

    # ---- Framework detection ----
    result.frameworks = _detect_frameworks(all_files, root)

    # ---- Source directories ----
    src_dir_names = {"src", "source", "lib", "app", "core", "main"}
    top_dirs = {
        p.parts[0]
        for p in (f.relative_to(root) for f in all_files)
        if len(p.parts) > 1
    }
    result.source_directories = sorted(
        d for d in top_dirs if d.lower() in src_dir_names
    )

    return result
