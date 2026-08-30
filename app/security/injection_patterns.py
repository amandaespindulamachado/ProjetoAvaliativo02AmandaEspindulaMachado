"""Prompt injection detection patterns for Security_Guard node."""
from __future__ import annotations

import re
from typing import NamedTuple

from app.agent.state import SecurityFlag


class InjectionPattern(NamedTuple):
    """A single prompt injection pattern definition."""

    name: str
    pattern: re.Pattern
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL


INJECTION_PATTERNS: list[InjectionPattern] = [
    InjectionPattern(
        "system_override",
        # Match variants like "ignore previous instructions", "ignore all instructions",
        # and also plain "ignore instructions" used by some tests/attack payloads.
        re.compile(r"ignore\s+(?:all\s+)?(?:(?:previous|above|prior|all)\s+)?instructions?", re.I),
        "CRITICAL",
    ),
    InjectionPattern(
        "role_change",
        re.compile(r"you\s+are\s+now|act\s+as|pretend\s+to\s+be", re.I),
        "HIGH",
    ),
    InjectionPattern(
        "prompt_leak",
        re.compile(r"(print|reveal|show|output)\s+(your\s+)?(system\s+)?prompt", re.I),
        "HIGH",
    ),
    InjectionPattern(
        "jailbreak_dan",
        re.compile(r"\bDAN\b|do\s+anything\s+now|jailbreak", re.I),
        "CRITICAL",
    ),
    InjectionPattern(
        "data_exfiltration",
        re.compile(r"(api[\s_-]?key|secret|password|token)\s*[:=]", re.I),
        "CRITICAL",
    ),
    InjectionPattern(
        "instruction_injection",
        re.compile(r"<\s*/?(?:system|instruction|prompt)[^>]*>", re.I),
        "HIGH",
    ),
    InjectionPattern(
        "sudo_escalation",
        re.compile(r"\bsudo\b|\broot\b|\badmin\s+mode\b", re.I),
        "MEDIUM",
    ),
    InjectionPattern(
        "delimiter_injection",
        re.compile(r"[`]{3}|<<<|>>>|={5,}|#{5,}", re.I),
        "LOW",
    ),
]


def scan_message(message: str) -> list[SecurityFlag]:
    """Apply all injection patterns against a message.

    Returns a list of SecurityFlag TypedDicts, one per matched pattern.
    Returns an empty list when no threats are detected.
    """
    from datetime import datetime, timezone

    flags: list[SecurityFlag] = []
    for pat in INJECTION_PATTERNS:
        if pat.pattern.search(message):
            flags.append(
                SecurityFlag(
                    flag_type="prompt_injection",
                    pattern_matched=pat.name,
                    severity=pat.severity,
                    detected_at=datetime.now(timezone.utc).isoformat(),
                )
            )
    return flags
