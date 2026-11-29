"""Technical analysis engine.

Pure functions over daily OHLCV bars (oldest to newest). Like the
fundamental quant engine, every number here is computed, never guessed
by an AI model. Indicators use the conventions most charting packages
share: SMA/EMA, RSI(14) with Wilder smoothing, MACD(12, 26, 9),
Bollinger Bands(20, 2 sigma), ATR(14).
"""

from __future__ import annotations

import math


def sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def ema_series(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) <= period:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def macd(closes: list[float]) -> dict:
    if len(closes) < 35:
        return {"macd": None, "signal": None, "histogram": None}
    fast = ema_series(closes, 12)
    slow = ema_series(closes, 26)
    line = [f - s for f, s in zip(fast, slow)]
    signal = ema_series(line, 9)
    return {
        "macd": line[-1],
        "signal": signal[-1],
        "histogram": line[-1] - signal[-1],
    }


def bollinger(closes: list[float], period: int = 20, mult: float = 2.0) -> dict:
    if len(closes) < period:
        return {"upper": None, "middle": None, "lower": None, "percent_b": None}
    window = closes[-period:]
    mid = sum(window) / period
    var = sum((v - mid) ** 2 for v in window) / period
    sd = math.sqrt(var)
    upper, lower = mid + mult * sd, mid - mult * sd
    pct_b = (closes[-1] - lower) / (upper - lower) if upper > lower else None
    return {"upper": upper, "middle": mid, "lower": lower, "percent_b": pct_b}


def atr(bars: list[dict], period: int = 14) -> float | None:
    if len(bars) <= period:
        return None
    trs = []
    for i in range(1, len(bars)):
        high, low, prev_close = bars[i]["high"], bars[i]["low"], bars[i - 1]["close"]
        trs.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    value = sum(trs[:period]) / period
    for tr in trs[period:]:
        value = (value * (period - 1) + tr) / period
    return value


def _cross(closes: list[float], fast_p: int, slow_p: int) -> str | None:
    """Golden / dead cross of two SMAs within the last 5 sessions."""
    if len(closes) < slow_p + 5:
        return None
    def diff_at(end: int) -> float:
        window = closes[:end]
        return sum(window[-fast_p:]) / fast_p - sum(window[-slow_p:]) / slow_p
    prev, now = diff_at(len(closes) - 1), diff_at(len(closes))
    if prev <= 0 < now:
        return "golden"
    if prev >= 0 > now:
        return "dead"
    return None


def analyze(bars: list[dict]) -> dict:
    """Full technical snapshot from daily bars, oldest to newest."""
    closes = [b["close"] for b in bars]
    last = closes[-1]
    out: dict = {"price": last, "sessions": len(bars)}
    for period in (5, 25, 75, 200):
        out[f"sma{period}"] = sma(closes, period)
    out["rsi14"] = rsi(closes)
    out.update({f"macd_{k}": v for k, v in macd(closes).items()})
    out["bollinger"] = bollinger(closes)
    out["atr14"] = atr(bars)
    high_52w = max(b["high"] for b in bars[-252:]) if bars else None
    low_52w = min(b["low"] for b in bars[-252:]) if bars else None
    out["high_52w"], out["low_52w"] = high_52w, low_52w
    out["position_52w"] = (
        (last - low_52w) / (high_52w - low_52w) if high_52w and high_52w > low_52w else None
    )
    out["cross_25_75"] = _cross(closes, 25, 75)
    out["cross_50_200"] = _cross(closes, 50, 200)
    out["return_1m"] = (last / closes[-22] - 1) if len(closes) > 22 else None
    out["return_3m"] = (last / closes[-64] - 1) if len(closes) > 64 else None
    out["return_6m"] = (last / closes[-127] - 1) if len(closes) > 127 else None

    # Composite trend score in [-4, +4]: price vs SMAs, SMA alignment,
    # MACD sign, RSI zone. A summary for readers, not a signal by itself.
    score = 0
    for period in (25, 75, 200):
        value = out.get(f"sma{period}")
        if value is not None:
            score += 1 if last > value else -1
    if out["macd_histogram"] is not None:
        score += 1 if out["macd_histogram"] > 0 else -1
    out["trend_score"] = score
    out["trend"] = (
        "strong uptrend" if score >= 3 else
        "uptrend" if score >= 1 else
        "strong downtrend" if score <= -3 else
        "downtrend" if score <= -1 else "sideways"
    )
    r = out["rsi14"]
    out["rsi_zone"] = (
        None if r is None else
        "overbought" if r >= 70 else "oversold" if r <= 30 else "neutral"
    )
    return out
