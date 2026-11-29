"""Deterministic quantitative engine.

All numbers in an analysis report come from here, never from an AI model.
Inputs are plain dicts built by the data layer so this module stays testable
without any network access.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Financials:
    ticker: str
    price: float
    shares_outstanding: float  # in units, not millions
    revenue: list[float] = field(default_factory=list)  # oldest to newest, annual
    eps: list[float] = field(default_factory=list)
    free_cash_flow: list[float] = field(default_factory=list)
    ebitda: float | None = None
    total_debt: float = 0.0
    cash: float = 0.0


def _last(values: list[float]) -> float | None:
    return values[-1] if values else None


def cagr(values: list[float], years: int | None = None) -> float | None:
    """Compound annual growth rate of a series, as a fraction."""
    if len(values) < 2 or values[0] <= 0 or values[-1] <= 0:
        return None
    n = years if years is not None else len(values) - 1
    if n <= 0:
        return None
    return (values[-1] / values[0]) ** (1 / n) - 1


def metrics(f: Financials) -> dict:
    """Valuation and quality multiples from the latest annual figures."""
    out: dict = {"ticker": f.ticker, "price": f.price}
    revenue = _last(f.revenue)
    eps = _last(f.eps)
    fcf = _last(f.free_cash_flow)
    market_cap = f.price * f.shares_outstanding if f.shares_outstanding else None
    net_debt = f.total_debt - f.cash
    out["market_cap"] = market_cap
    out["net_debt"] = net_debt
    out["revenue_ttm"] = revenue
    out["eps_ttm"] = eps
    out["fcf_ttm"] = fcf
    out["per"] = (f.price / eps) if eps and eps > 0 else None
    out["psr"] = (market_cap / revenue) if market_cap and revenue else None
    if market_cap is not None and f.ebitda:
        out["ev_ebitda"] = (market_cap + net_debt) / f.ebitda
    else:
        out["ev_ebitda"] = None
    out["fcf_margin"] = (fcf / revenue) if fcf is not None and revenue else None
    out["net_debt_to_ebitda"] = (net_debt / f.ebitda) if f.ebitda else None
    # Growth is judged on the most recent five fiscal years, not on the
    # full EDGAR history (which can span decades and mixes business eras).
    out["revenue_cagr"] = cagr(f.revenue[-5:])
    out["eps_cagr"] = cagr([v for v in f.eps[-5:] if v > 0]) if all(v > 0 for v in f.eps[-5:]) else None
    return out


def scenario_targets(f: Financials, m: dict, horizon_years: int = 5) -> dict:
    """Bull / base / bear target prices from a revenue-multiple model.

    Growth assumptions are anchored on the historical revenue CAGR and the
    exit multiple on the current PSR. This is a simplified, transparent
    model: every assumption is returned alongside the targets so a reader
    (or an AI role) can challenge it.
    """
    revenue = _last(f.revenue)
    psr = m.get("psr")
    if not revenue or not psr or not f.shares_outstanding:
        return {"bull": None, "base": None, "bear": None, "assumptions": {}}
    hist = m.get("revenue_cagr") or 0.05
    growth = {
        "bull": min(hist + 0.05, 0.40),
        "base": max(min(hist, 0.30), -0.02),
        "bear": max(hist - 0.05, -0.05),
    }
    multiple_adj = {"bull": 1.2, "base": 1.0, "bear": 0.7}
    targets: dict = {}
    for name in ("bull", "base", "bear"):
        future_revenue = revenue * (1 + growth[name]) ** horizon_years
        future_value = future_revenue * psr * multiple_adj[name]
        # Discount back at 10% a year so targets are in today's terms.
        targets[name] = (future_value / f.shares_outstanding) / (1.10 ** horizon_years)
    targets["assumptions"] = {
        "horizon_years": horizon_years,
        "revenue_growth": growth,
        "exit_psr": psr,
        "multiple_adjustment": multiple_adj,
        "discount_rate": 0.10,
        "historical_revenue_cagr": hist,
    }
    return targets


def consensus(targets_by_role: dict[str, dict]) -> dict:
    """Median target per scenario across roles. Median, not mean, so one
    outlier role cannot drag the consensus."""
    out: dict = {}
    for scenario in ("bull", "base", "bear"):
        values = sorted(
            t[scenario]
            for t in targets_by_role.values()
            if t.get(scenario) is not None and not math.isnan(t[scenario])
        )
        if not values:
            out[scenario] = None
        elif len(values) % 2 == 1:
            out[scenario] = values[len(values) // 2]
        else:
            out[scenario] = (values[len(values) // 2 - 1] + values[len(values) // 2]) / 2
    return out
