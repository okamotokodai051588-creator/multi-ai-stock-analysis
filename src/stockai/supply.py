"""Supply and demand (order-flow proxy) engine.

Free data cannot see the real order book, so this module measures what
is observable:
- Volume structure: average volume trend, latest volume versus its
  averages, up-day versus down-day volume (accumulation / distribution).
- OBV (on-balance volume) direction over 1 and 3 months.
- Volume profile: which price zones absorbed the most volume recently.
- Short interest (Nasdaq, settlement-based, roughly twice a month):
  level, change since the previous settlement, days to cover.
"""

from __future__ import annotations


def _avg(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def obv_series(bars: list[dict]) -> list[float]:
    out = [0.0]
    for i in range(1, len(bars)):
        if bars[i]["close"] > bars[i - 1]["close"]:
            out.append(out[-1] + bars[i]["volume"])
        elif bars[i]["close"] < bars[i - 1]["close"]:
            out.append(out[-1] - bars[i]["volume"])
        else:
            out.append(out[-1])
    return out


def volume_profile(bars: list[dict], bins: int = 8, lookback: int = 126) -> list[dict]:
    """Volume by price zone over roughly the last 6 months. Each day's
    volume is attributed to its close-price bin: an approximation, since
    intraday distribution is not available from daily bars."""
    recent = bars[-lookback:]
    if not recent:
        return []
    lo = min(b["low"] for b in recent)
    hi = max(b["high"] for b in recent)
    if hi <= lo:
        return []
    width = (hi - lo) / bins
    totals = [0.0] * bins
    for b in recent:
        idx = min(int((b["close"] - lo) / width), bins - 1)
        totals[idx] += b["volume"]
    total = sum(totals) or 1.0
    return [
        {"zone_low": lo + i * width, "zone_high": lo + (i + 1) * width, "share": t / total}
        for i, t in enumerate(totals)
    ]


def analyze(bars: list[dict], short_interest: list[dict] | None = None) -> dict:
    volumes = [b["volume"] for b in bars]
    closes = [b["close"] for b in bars]
    out: dict = {}
    out["volume_latest"] = volumes[-1] if volumes else None
    out["volume_avg20"] = _avg(volumes, 20)
    out["volume_avg60"] = _avg(volumes, 60)
    if out["volume_avg20"]:
        out["volume_ratio_20"] = volumes[-1] / out["volume_avg20"]
    if out["volume_avg20"] and out["volume_avg60"]:
        out["volume_trend"] = out["volume_avg20"] / out["volume_avg60"]

    up_vol = down_vol = 0.0
    for i in range(max(1, len(bars) - 60), len(bars)):
        if closes[i] > closes[i - 1]:
            up_vol += volumes[i]
        elif closes[i] < closes[i - 1]:
            down_vol += volumes[i]
    out["up_down_volume_ratio_60d"] = (up_vol / down_vol) if down_vol else None

    obv = obv_series(bars)
    out["obv_change_1m"] = (obv[-1] - obv[-22]) if len(obv) > 22 else None
    out["obv_change_3m"] = (obv[-1] - obv[-64]) if len(obv) > 64 else None

    profile = volume_profile(bars)
    out["volume_profile_top_zone"] = (
        max(profile, key=lambda z: z["share"]) if profile else None
    )
    out["volume_profile"] = profile

    if short_interest:
        latest = short_interest[0]
        prev = short_interest[1] if len(short_interest) > 1 else None
        out["short_interest"] = {
            "settlement_date": latest.get("settlement_date"),
            "shares_short": latest.get("shares_short"),
            "days_to_cover": latest.get("days_to_cover"),
            "change_vs_prev": (
                (latest["shares_short"] / prev["shares_short"] - 1)
                if prev and prev.get("shares_short") else None
            ),
        }
    else:
        out["short_interest"] = None

    # Plain-language balance read for the report header.
    signals = []
    if out.get("up_down_volume_ratio_60d") is not None:
        signals.append("accumulation" if out["up_down_volume_ratio_60d"] > 1.05 else
                       "distribution" if out["up_down_volume_ratio_60d"] < 0.95 else "balanced")
    si = out.get("short_interest") or {}
    if si.get("days_to_cover") is not None:
        signals.append("heavy short cover need" if si["days_to_cover"] >= 5 else
                       "light short interest" if si["days_to_cover"] <= 2 else "moderate short interest")
    out["balance_signals"] = signals
    return out
