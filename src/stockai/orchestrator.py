"""Orchestrator: independent analysis, one rebuttal round, consensus.

The same data pack goes to every role. Roles do not see each other in
round 1. In round 2 each role receives the other roles' round-1 summaries
and may revise its targets. The coordinator (this module) never averages
away disagreement: it reports the median and the spread.
"""

from __future__ import annotations

import json

from . import quant, supply, technicals
from .roles import OUTPUT_INSTRUCTION, ROLES, Role, provider_for


def build_data_pack(financials, bars: list[dict] | None = None,
                    short_interest: list[dict] | None = None) -> dict:
    m = quant.metrics(financials)
    targets = quant.scenario_targets(financials, m)
    pack = {
        "ticker": financials.ticker,
        "metrics": m,
        "scenario_targets": targets,
        "history": {
            "revenue": financials.revenue,
            "eps": financials.eps,
            "free_cash_flow": financials.free_cash_flow,
        },
    }
    if bars:
        pack["technicals"] = technicals.analyze(bars)
        pack["supply_demand"] = supply.analyze(bars, short_interest)
    return pack


def _prompt(role: Role, data_pack: dict, rebuttal_context: str | None) -> str:
    base = (
        f"You are the {role.display}. Your mission: {role.mission}\n"
        f"Analyze {data_pack['ticker']} from this data pack only. "
        "Do not invent numbers that are not in the pack.\n"
        f"DATA PACK:\n{json.dumps(data_pack, indent=1, default=str)}\n"
    )
    if rebuttal_context:
        base += (
            "REBUTTAL ROUND. The other roles concluded:\n"
            f"{rebuttal_context}\n"
            "Challenge anything you disagree with, then give your revised view.\n"
        )
    return base + OUTPUT_INSTRUCTION


def run_analysis(data_pack: dict) -> dict:
    round1: dict[str, dict] = {}
    providers: dict[str, str] = {}
    for role in ROLES:
        provider = provider_for(role)
        providers[role.key] = provider.name
        round1[role.key] = provider.analyze(role, _prompt(role, data_pack, None), data_pack)

    summaries = "\n".join(
        f"- {key}: rating={a['rating']}, targets={a['targets']}, thesis={a['thesis']}"
        for key, a in round1.items()
    )
    round2: dict[str, dict] = {}
    for role in ROLES:
        provider = provider_for(role)
        others = "\n".join(
            line for line in summaries.splitlines() if not line.startswith(f"- {role.key}:")
        )
        try:
            round2[role.key] = provider.analyze(role, _prompt(role, data_pack, others), data_pack)
        except Exception:
            round2[role.key] = round1[role.key]

    final = round2
    consensus = quant.consensus({k: a["targets"] for k, a in final.items()})
    return {
        "ticker": data_pack["ticker"],
        "data_pack": data_pack,
        "providers": providers,
        "round1": round1,
        "round2": round2,
        "consensus_targets": consensus,
    }
