"""
Shared prompt templates for AUTONOVA AI engine.
"""


def intent_system_prompt() -> str:
    return (
        "You are a senior software architect. Analyze function signatures to determine "
        "their intended purpose. Focus on naming, parameters, and documentation - "
        "not implementation details. Return valid JSON only."
    )


def test_system_prompt(lang: str) -> str:
    prompts = {
        "Python": (
            "You are an expert Python test engineer. "
            "Generate pytest test functions from function intent descriptions.\n\n"
            "RULES:\n"
            "- Base tests on the INTENT description, NOT the implementation code\n"
            "- Name tests: test_{function_name}_{scenario}\n"
            "- Each function needs: 1 normal case, 1 edge case, 1 error case\n"
            "- Use @pytest.mark.parametrize for multiple inputs\n"
            "- Return ONLY test function definitions - no imports, no class wrappers\n"
        ),
        "Java": (
            "You are an expert Java test engineer using JUnit 5.\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- Method names: should{Behavior}When{Condition}()\n"
            "- Use @Test, assertEquals, assertThrows\n"
            "- Return ONLY @Test method definitions\n"
        ),
        "JavaScript": (
            "You are an expert JavaScript test engineer using Jest.\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- Use describe() per function, it()/test() per case\n"
            "- Return ONLY the describe() blocks\n"
        ),
        "C": (
            "You are an expert C test engineer.\n"
            "RULES:\n"
            "- Base tests on the INTENT, not the implementation\n"
            "- Function names: void test_{name}_{scenario}()\n"
            "- Use assert() for assertions\n"
            "- Return ONLY void test_...() function definitions\n"
        ),
    }
    return prompts.get(lang, f"Generate comprehensive tests for {lang} functions.")


def security_system_prompt(lang: str) -> str:
    return (
        f"You are an expert application security engineer performing a code audit.\n"
        f"Analyze the provided {lang} source code for security vulnerabilities.\n"
        f"Return a JSON object with: issues[], overall_risk, summary, scanned_files."
    )


def improvement_system_prompt(lang: str, failure_type: str = "unknown") -> str:
    ext_map = {"Python": "python", "Java": "java", "JavaScript": "javascript", "C": "c"}
    ext = ext_map.get(lang, "python")
    delim = "#" if lang == "Python" else "//"
    return (
        f"You are an expert {lang} software engineer. Fix failing tests.\n"
        f"Return MODIFIED_FILE blocks:\n"
        f"{delim} MODIFIED_FILE: relative/path/to/file\n"
        f"```{ext}\n<complete file>\n```\n"
        f"If nothing can be changed: NO_CHANGES_NEEDED"
    )


def docs_system_prompt() -> str:
    return (
        "You are a technical writer generating precise, helpful code documentation. "
        "Return valid JSON only."
    )
