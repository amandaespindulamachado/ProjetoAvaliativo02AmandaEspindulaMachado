"""Prompt template loader and validator."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def _extract_placeholders_from_header(template: str) -> list[str]:
    """Parse # PLACEHOLDERS: {a}, {b} line from template header."""
    match = re.search(r"#\s*PLACEHOLDERS\s*:\s*(.+)", template)
    if not match:
        return []
    raw = match.group(1)
    return re.findall(r"\{(\w+)\}", raw)


def load_prompt(name: str, prompts_dir: str = "prompts/v1") -> str:
    """Load a prompt template by name from prompts_dir/{name}.txt.

    Raises FileNotFoundError if the file does not exist.
    """
    path = Path(prompts_dir) / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Template de prompt não encontrado: '{path}'")
    return path.read_text(encoding="utf-8")


def validate_prompt(name: str, template: str, expected_placeholders: list[str] | None = None) -> None:
    """Validate a prompt template.

    Raises ValueError if:
    - Template is empty or whitespace-only
    - Any expected placeholder is missing from the template body
    """
    if not template or not template.strip():
        raise ValueError(f"Template de prompt '{name}' está vazio.")

    # Determine expected placeholders
    placeholders = expected_placeholders
    if placeholders is None:
        placeholders = _extract_placeholders_from_header(template)

    # Check each placeholder against the template body (after the header comments)
    body = re.sub(r"^(#[^\n]*\n)+", "", template, flags=re.MULTILINE)
    missing = [p for p in placeholders if f"{{{p}}}" not in body]
    if missing:
        raise ValueError(
            f"Template de prompt '{name}' está faltando os placeholders: {missing}"
        )


def load_and_validate_prompt(name: str, prompts_dir: str = "prompts/v1") -> str:
    """Load a prompt and validate it in one step.

    Called during application startup — any failure should be fatal.
    """
    template = load_prompt(name, prompts_dir)
    validate_prompt(name, template)
    return template


def format_prompt(template: str, **kwargs: object) -> str:
    """Replace {placeholder} in template with provided values.

    Unknown placeholders are left as-is.
    """
    result = template
    for key, value in kwargs.items():
        result = result.replace(f"{{{key}}}", str(value) if value is not None else "")
    return result


def load_all_prompts(prompts_dir: str = "prompts/v1") -> dict[str, str]:
    """Load and validate all prompts required by the agent.

    Exits the process with code 1 if any template is invalid.
    """
    required = ["classifier", "security_guard", "response_generator"]
    templates: dict[str, str] = {}
    errors: list[str] = []

    for name in required:
        try:
            templates[name] = load_and_validate_prompt(name, prompts_dir)
        except (FileNotFoundError, ValueError) as exc:
            errors.append(str(exc))

    if errors:
        for err in errors:
            print(f"FATAL: {err}", file=sys.stderr)
        sys.exit(1)

    return templates
