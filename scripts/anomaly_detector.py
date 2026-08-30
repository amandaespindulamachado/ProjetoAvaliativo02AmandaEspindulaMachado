#!/usr/bin/env python3
"""Anomaly detector — analyzes CI logs for anomalies using LLM and posts to PR."""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_junit_xml(path: Path) -> dict:
    """Parse JUnit XML report and return summary."""
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        suites = root.findall(".//testsuite") or [root]
        total = failures = errors = skipped = 0
        test_names: list[str] = []
        failed_tests: list[str] = []
        for suite in suites:
            total += int(suite.get("tests", 0))
            failures += int(suite.get("failures", 0))
            errors += int(suite.get("errors", 0))
            skipped += int(suite.get("skipped", 0))
            for tc in suite.findall("testcase"):
                name = f"{tc.get('classname', '')}.{tc.get('name', '')}"
                test_names.append(name)
                if tc.find("failure") is not None or tc.find("error") is not None:
                    failed_tests.append(name)
        return {
            "file": path.name,
            "total": total,
            "failures": failures,
            "errors": errors,
            "skipped": skipped,
            "passed": total - failures - errors - skipped,
            "failed_tests": failed_tests,
        }
    except Exception as exc:
        return {"file": path.name, "parse_error": str(exc)}


def load_coverage_json(reports_dir: Path) -> dict | None:
    """Load coverage.json if present."""
    cov_file = reports_dir / "coverage.json"
    if cov_file.exists():
        try:
            with open(cov_file) as f:
                data = json.load(f)
            return {"percent_covered": data.get("totals", {}).get("percent_covered", 0)}
        except Exception:
            pass
    return None


def analyze_with_llm(summary: str) -> dict:
    """Use LLM to analyze CI log summary and detect anomalies."""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")

        prompt = f"""Você é um especialista em DevOps e qualidade de software.
Analise o seguinte resumo de logs de CI/CD e identifique anomalias.

## Dados do Pipeline
{summary}

## O que verificar
1. Aumento de warnings acima de 20% vs execução anterior
2. Queda de cobertura de testes acima de 5 pontos percentuais
3. 2 ou mais falhas intermitentes no mesmo teste
4. Taxa de falha acima do esperado
5. Padrões suspeitos de degradação

## Responda APENAS em JSON
{{
  "anomalies_detected": true/false,
  "anomalies": [
    {{
      "type": "tipo da anomalia",
      "stage": "etapa afetada (lint/unit_tests/integration_tests)",
      "description": "descrição em pt-BR",
      "risk_level": "LOW/MEDIUM/HIGH"
    }}
  ],
  "overall_risk": "LOW/MEDIUM/HIGH",
  "recommendation": "recomendação concisa em pt-BR"
}}"""

        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        raw = resp.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw)
    except Exception as exc:
        return {
            "anomalies_detected": False,
            "anomalies": [],
            "overall_risk": "LOW",
            "recommendation": f"Análise automática indisponível: {exc}",
            "error": str(exc),
        }


def post_pr_comment(body: str, pr_number: str, github_token: str) -> bool:
    """Post a comment to a GitHub PR."""
    try:
        import httpx

        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if not repo:
            print("GITHUB_REPOSITORY not set — saving report as artifact only.")
            return False

        url = f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments"
        r = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {github_token}",
                "Accept": "application/vnd.github+json",
            },
            json={"body": body},
            timeout=15,
        )
        return r.status_code == 201
    except Exception as exc:
        print(f"Warning: failed to post PR comment: {exc}")
        return False


def build_report_markdown(analysis: dict, summaries: list[dict]) -> str:
    """Build a Markdown report from the analysis."""
    lines = ["## 🤖 Análise de Anomalias — CI Pipeline\n"]

    # Test summaries
    lines.append("### 📊 Resumo dos Testes\n")
    for s in summaries:
        if "parse_error" in s:
            lines.append(f"- **{s['file']}**: ⚠️ Erro ao parsear ({s['parse_error']})")
        else:
            icon = "✅" if s["failures"] == 0 and s["errors"] == 0 else "❌"
            lines.append(
                f"- {icon} **{s['file']}**: {s['passed']}/{s['total']} passaram "
                f"({s['failures']} falhas, {s['errors']} erros)"
            )
            if s["failed_tests"]:
                for t in s["failed_tests"][:3]:
                    lines.append(f"  - `{t}`")
    lines.append("")

    # Anomalies
    if analysis.get("anomalies_detected"):
        risk_icon = {"LOW": "🟡", "MEDIUM": "🟠", "HIGH": "🔴"}.get(analysis.get("overall_risk", "LOW"), "⚪")
        lines.append(f"### {risk_icon} Anomalias Detectadas (Risco: {analysis.get('overall_risk', 'N/A')})\n")
        for a in analysis.get("anomalies", []):
            risk = a.get("risk_level", "LOW")
            r_icon = {"LOW": "🟡", "MEDIUM": "🟠", "HIGH": "🔴"}.get(risk, "⚪")
            lines.append(f"- {r_icon} **{a.get('type', '?')}** [{a.get('stage', '?')}]")
            lines.append(f"  > {a.get('description', '')}")
        lines.append("")
        lines.append(f"**Recomendação:** {analysis.get('recommendation', '')}\n")
    else:
        lines.append("### ✅ Nenhuma anomalia detectada\n")
        lines.append(f"*{analysis.get('recommendation', 'Pipeline saudável.')}*\n")

    return "\n".join(lines)


def main(reports_dir: str = "reports") -> None:
    path = Path(reports_dir)
    xml_files = list(path.glob("*.xml"))

    summaries = [parse_junit_xml(f) for f in xml_files]
    coverage = load_coverage_json(path)

    summary_text = json.dumps({"test_summaries": summaries, "coverage": coverage}, indent=2)
    analysis = analyze_with_llm(summary_text)

    report_md = build_report_markdown(analysis, summaries)
    print(report_md)

    # Save as artifact
    out = path / "anomaly-report.md"
    out.write_text(report_md, encoding="utf-8")
    print(f"\nReport saved to {out}")

    # Post to PR if running in CI
    pr_number = os.environ.get("PR_NUMBER", "")
    github_token = os.environ.get("GITHUB_TOKEN", "")
    if pr_number and github_token:
        success = post_pr_comment(report_md, pr_number, github_token)
        if success:
            print(f"✅ Comment posted to PR #{pr_number}")

    # Exit with error if HIGH risk
    if analysis.get("overall_risk") == "HIGH":
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "reports")
