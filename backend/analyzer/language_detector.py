"""
Part of Phase 2 - Code Analysis: Language Detection

Detects programming languages present in a project directory by
examining file extensions and indicator files (e.g. requirements.txt,
package.json, pom.xml).

Supports: Python, Java, C, JavaScript, TypeScript.
"""

import os
from pathlib import Path
from typing import Dict, List, Set


# ---------------------------------------------------------------------------
# Language detection signals
# ---------------------------------------------------------------------------

LANGUAGE_SIGNALS: Dict[str, Dict[str, Set[str]]] = {
    "Python": {
        "extensions": {".py"},
        "indicator_files": {
            "requirements.txt", "pyproject.toml", "setup.py",
            "setup.cfg", "Pipfile", "Pipfile.lock", "poetry.lock",
        },
    },
    "Java": {
        "extensions": {".java"},
        "indicator_files": {
            "pom.xml", "build.gradle", "build.gradle.kts",
            "gradlew", "gradlew.bat",
        },
    },
    "C": {
        "extensions": {".c", ".h"},
        "indicator_files": {
            "Makefile", "makefile", "CMakeLists.txt",
        },
    },
    "JavaScript": {
        "extensions": {".js", ".jsx", ".mjs", ".cjs"},
        "indicator_files": {"package.json"},
    },
    "TypeScript": {
        "extensions": {".ts", ".tsx"},
        "indicator_files": {"tsconfig.json"},
    },
}

# Directories to skip when scanning
SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".venv", "venv", "env", ".env",
    "build", "dist", "target", "out", ".gradle", ".mvn", "coverage",
    ".nyc_output", ".idea", ".vscode", ".vs",
}


def detect_languages(root: Path) -> List[str]:
    """
    Scan a project directory and return a list of detected languages.

    Args:
        root: Path to the project root directory.

    Returns:
        List of language name strings, e.g. ["Python", "JavaScript"].
    """
    if not root.exists() or not root.is_dir():
        return []

    # Collect all file extensions and file names using safe os.walk
    extension_counts: Dict[str, int] = {}
    file_names_lower: Set[str] = set()

    for dirpath, dirnames, filenames in os.walk(
        str(root), onerror=lambda e: None
    ):
        # Prune skip dirs so os.walk never descends into them
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            ext = Path(fname).suffix.lower()
            if ext:
                extension_counts[ext] = extension_counts.get(ext, 0) + 1
            file_names_lower.add(fname.lower())

    # Match against language signals
    detected: List[str] = []
    for lang, signals in LANGUAGE_SIGNALS.items():
        has_ext = any(ext in extension_counts for ext in signals["extensions"])
        has_indicator = any(
            ind.lower() in file_names_lower for ind in signals["indicator_files"]
        )
        if has_ext or has_indicator:
            detected.append(lang)

    return detected
