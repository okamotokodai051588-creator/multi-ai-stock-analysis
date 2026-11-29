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
    ]
    tech = result["data_pack"].get("technicals")
    if tech:
        bb = tech.get("bollinger", {})
        lines += [
            "## Technicals",
            "",
            f"- Trend: {tech.get('trend')} (score {_fmt(tech.get('trend_score'), 0)} of 4) / RSI14: {_fmt(tech.get('rsi14'), 1)} ({tech.get('rsi_zone')})",
            f"- SMA 5 / 25 / 75 / 200: {_fmt(tech.get('sma5'))} / {_fmt(tech.get('sma25'))} / {_fmt(tech.get('sma75'))} / {_fmt(tech.get('sma200'))}",
            f"- MACD: {_fmt(tech.get('macd_macd'), 2)} (signal {_fmt(tech.get('macd_signal'), 2)}, histogram {_fmt(tech.get('macd_histogram'), 2)})",
            f"- Bollinger(20, 2σ): upper {_fmt(bb.get('upper'))} / mid {_fmt(bb.get('middle'))} / lower {_fmt(bb.get('lower'))} (%B {_fmt(bb.get('percent_b'), 2)})",
            f"- ATR14: {_fmt(tech.get('atr14'))} / 52-week position: {_fmt(tech.get('position_52w'), 2)} (high {_fmt(tech.get('high_52w'))}, low {_fmt(tech.get('low_52w'))})",
            f"- Returns 1M / 3M / 6M: {_fmt(tech.get('return_1m'), 3)} / {_fmt(tech.get('return_3m'), 3)} / {_fmt(tech.get('return_6m'), 3)}",
            f"- Crosses (recent): 25/75 {tech.get('cross_25_75') or 'none'}, 50/200 {tech.get('cross_50_200') or 'none'}",
            "",
        ]
    sd = result["data_pack"].get("supply_demand")
    if sd:
        si = sd.get("short_interest") or {}
        zone = sd.get("volume_profile_top_zone") or {}
        lines += [
            "## Supply and demand",
            "",
            f"- Volume: latest {_fmt(sd.get('volume_latest'), 0)} vs 20-day avg {_fmt(sd.get('volume_avg20'), 0)} (ratio {_fmt(sd.get('volume_ratio_20'), 2)}), 20d/60d trend {_fmt(sd.get('volume_trend'), 2)}",
            f"- Up-day / down-day volume (60d): {_fmt(sd.get('up_down_volume_ratio_60d'), 2)} / OBV change 1M: {_fmt(sd.get('obv_change_1m'), 0)}",
            f"- Heaviest volume zone (6M): {_fmt(zone.get('zone_low'))} - {_fmt(zone.get('zone_high'))} ({_fmt(zone.get('share'), 2)} of volume)",
            f"- Short interest ({si.get('settlement_date', 'n/a')}): {_fmt(si.get('shares_short'), 0)} shares, days to cover {_fmt(si.get('days_to_cover'), 1)}, change vs prev {_fmt(si.get('change_vs_prev'), 3)}",
            f"- Balance signals: {', '.join(sd.get('balance_signals', []))}",
            "",
        ]
    lines += [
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
