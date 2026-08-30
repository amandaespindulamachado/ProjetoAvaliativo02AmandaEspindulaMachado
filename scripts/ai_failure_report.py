#!/usr/bin/env python3
"""AI Failure Report — generates fix suggestions for failed integration tests."""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_failed_tests(xml_path: Path) -> list[dict]:
    """Extract failed test cases from JUnit XML."""
    failed = []
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        for tc in root.findall(".//testcase"):
            failure = tc.find("failure")
            error = tc.find("error")
            problem = failure or error
            if problem is not None:
                failed.append({
                    "test_name": tc.get("name", "unknown"),
                    "class_name": tc.get("classname", ""),
                    "error_message": problem.get("message", ""),
                    "stack_trace": (problem.text or "")[:800],
                })
    except Exception as exc:
        print(f"Warning: failed to parse {xml_path}: {exc}")
    return failed


def generate_fix_suggestion(test: dict) -> str:
    """Use LLM to suggest a fix for a failed test."""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")

        prompt = f"""Você é um engenheiro de software especialista em Python e testes automatizados.
Um teste falhou no pipeline de CI. Analise a falha e sugira uma correção.

## Teste com falha
Nome: {test['test_name']}
Classe: {test['class_name']}
Mensagem de erro: {test['error_message']}

## Stack trace
```
{test['stack_trace']}
```

## Sua tarefa
1. Explique brevemente a causa provável da falha (2-3 linhas)
2. Sugira pelo menos 1 ação corretiva concreta
3. Indique se é problema de código de produção ou de teste

Responda em português brasileiro, de forma clara e direta.
"""
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=400,
        )
        return resp.choices[0].message.content.strip()
    except Exception as exc:
        return f"Sugestão automática indisponível: {exc}"


def build_report(failed_tests: list[dict], suggestions: list[str]) -> str:
    """Build Markdown failure report with AI suggestions."""
    lines = ["# 🔴 Relatório de Falhas — Testes de Integração\n"]
    lines.append(f"**Total de falhas:** {len(failed_tests)}\n")

    for i, (test, suggestion) in enumerate(zip(failed_tests, suggestions), 1):
        lines.append(f"---\n## Falha {i}: `{test['test_name']}`\n")
        lines.append(f"**Classe:** `{test['class_name']}`")
        lines.append(f"**Mensagem de erro:** `{test['error_message']}`\n")
        if test["stack_trace"]:
            lines.append("**Stack trace:**")
            lines.append(f"```\n{test['stack_trace']}\n```\n")
        lines.append("### 💡 Sugestão de correção (gerada por IA)\n")
        lines.append(suggestion)
        lines.append("")

    if not failed_tests:
        lines.append("✅ Nenhuma falha encontrada.")

    return "\n".join(lines)


def main(xml_path: str) -> None:
    path = Path(xml_path)
    if not path.exists():
        print(f"File not found: {xml_path}", file=sys.stderr)
        sys.exit(1)

    failed = parse_failed_tests(path)
    if not failed:
        print("✅ No failed tests found.")
        return

    print(f"Found {len(failed)} failed test(s). Generating AI suggestions...")
    suggestions = [generate_fix_suggestion(t) for t in failed]

    report = build_report(failed, suggestions)
    print(report)

    out = Path("reports") / "ai-failure-report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"\nReport saved to {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python ai_failure_report.py <junit-xml-path>")
        sys.exit(1)
    main(sys.argv[1])
