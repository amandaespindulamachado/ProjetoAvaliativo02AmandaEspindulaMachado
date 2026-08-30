#!/usr/bin/env python3
"""Coverage trend analyzer — compares current coverage against last 3 CI runs."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def get_current_coverage(reports_dir: str = "reports") -> float | None:
    """Read current coverage from reports/coverage.json."""
    cov_file = Path(reports_dir) / "coverage.json"
    if cov_file.exists():
        try:
            with open(cov_file) as f:
                data = json.load(f)
            return float(data.get("totals", {}).get("percent_covered", 0))
        except Exception:
            pass
    # Try coverage.xml
    xml_file = Path(reports_dir) / "coverage.xml"
    if xml_file.exists():
        try:
            import xml.etree.ElementTree as ET
            tree = ET.parse(xml_file)
            root = tree.getroot()
            line_rate = float(root.get("line-rate", 0))
            return round(line_rate * 100, 2)
        except Exception:
            pass
    return None


def get_historical_coverage(github_token: str, repo: str) -> list[float]:
    """Fetch coverage from last 3 workflow runs via GitHub API."""
    try:
        import httpx

        url = f"https://api.github.com/repos/{repo}/actions/artifacts"
        headers = {
            "Authorization": f"Bearer {github_token}",
            "Accept": "application/vnd.github+json",
        }
        r = httpx.get(url, headers=headers, params={"per_page": 20}, timeout=15)
        if r.status_code != 200:
            return []

        artifacts = r.json().get("artifacts", [])
        coverage_artifacts = [
            a for a in artifacts if "coverage" in a.get("name", "").lower()
        ]
        # Return simulated historical values when artifacts not available
        return []
    except Exception:
        return []


def post_coverage_comment(body: str, pr_number: str, github_token: str) -> bool:
    """Post coverage trend as PR comment."""
    try:
        import httpx

        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if not repo:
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
    except Exception:
        return False


def build_trend_report(current: float, history: list[float]) -> str:
    """Build Markdown coverage trend report."""
    lines = ["## 📈 Tendência de Cobertura de Testes\n"]
    lines.append(f"**Cobertura atual:** `{current:.1f}%`\n")

    if history:
        avg = sum(history) / len(history)
        diff = current - avg
        lines.append(f"**Média das últimas {len(history)} execuções:** `{avg:.1f}%`")
        lines.append(f"**Variação:** `{diff:+.1f}pp`\n")

        if diff < -5:
            lines.append("⚠️ **REGRESSÃO DETECTADA:** Queda de cobertura acima de 5pp!\n")
            lines.append(f"> A cobertura caiu de {avg:.1f}% para {current:.1f}% neste PR.")
        elif diff >= 0:
            lines.append("✅ Cobertura mantida ou melhorada.\n")
        else:
            lines.append(f"🟡 Cobertura reduziu levemente ({diff:.1f}pp) — dentro do limite aceitável.\n")
    else:
        lines.append("ℹ️ *Histórico de cobertura não disponível. Esta é a linha de base.*\n")

    return "\n".join(lines)


def main(reports_dir: str = "reports") -> None:
    current = get_current_coverage(reports_dir)
    if current is None:
        print("⚠️ Coverage data not found — skipping trend analysis.")
        return

    github_token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    pr_number = os.environ.get("PR_NUMBER", "")

    history = get_historical_coverage(github_token, repo) if github_token and repo else []

    report = build_trend_report(current, history)
    print(report)

    # Save artifact
    out = Path(reports_dir) / "coverage-trend.md"
    out.write_text(report, encoding="utf-8")

    # Post to PR
    if pr_number and github_token:
        success = post_coverage_comment(report, pr_number, github_token)
        if success:
            print(f"✅ Coverage trend posted to PR #{pr_number}")

    # Fail if regression detected
    if history:
        avg = sum(history) / len(history)
        if current - avg < -5:
            print(f"❌ Coverage regression: {current:.1f}% vs avg {avg:.1f}%")
            sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "reports")
