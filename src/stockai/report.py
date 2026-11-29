"""Render a saved Markdown report from an orchestrator result."""

from __future__ import annotations

from datetime import date
from pathlib import Path


def _fmt(value, digits=2):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return str(value)


def render(result: dict) -> str:
    m = result["data_pack"]["metrics"]
    c = result["consensus_targets"]
    lines = [
        f"# {result['ticker']} multi-AI analysis",
        "",
        f"Date: {date.today().isoformat()}",
        "",
        "This is analysis support, not investment advice.",
        "",
        "## Market and fundamentals",
        "",
        f"- Price: {_fmt(m.get('price'))}",
        f"- PER: {_fmt(m.get('per'))} / PSR: {_fmt(m.get('psr'))} / EV/EBITDA: {_fmt(m.get('ev_ebitda'))}",
        f"- Revenue (latest annual): {_fmt(m.get('revenue_ttm'), 0)}",
        f"- EPS: {_fmt(m.get('eps_ttm'))} / FCF margin: {_fmt(m.get('fcf_margin'), 3)}",
        f"- Revenue CAGR: {_fmt(m.get('revenue_cagr'), 3)} / Net debt to EBITDA: {_fmt(m.get('net_debt_to_ebitda'))}",
        "",
        "## Consensus targets (median across roles, after rebuttal)",
        "",
        f"- Bull: {_fmt(c.get('bull'))} / Base: {_fmt(c.get('base'))} / Bear: {_fmt(c.get('bear'))}",
        "",
        "## Each role, after the rebuttal round",
        "",
    ]
    for key, a in result["round2"].items():
        provider = result["providers"].get(key, "?")
        t = a["targets"]
        lines += [
            f"### {key} (provider: {provider})",
            "",
            f"- Rating: {a['rating']} / Confidence: {a.get('confidence', 'n/a')}",
            f"- Targets: bull {_fmt(t.get('bull'))}, base {_fmt(t.get('base'))}, bear {_fmt(t.get('bear'))}",
            f"- Thesis: {a['thesis']}",
            f"- Risks: {'; '.join(a.get('risks', []))}",
            "",
        ]
    lines += ["## Round 1 (independent, before rebuttal)", ""]
    for key, a in result["round1"].items():
        t = a["targets"]
        lines.append(
            f"- {key}: {a['rating']}, bull {_fmt(t.get('bull'))}, "
            f"base {_fmt(t.get('base'))}, bear {_fmt(t.get('bear'))}"
        )
    return "\n".join(lines) + "\n"


def save(result: dict, out_dir: str = "reports") -> Path:
    path = Path(out_dir) / result["ticker"] / f"{date.today().isoformat()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(result), encoding="utf-8")
    return path
