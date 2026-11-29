import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stockai.supply import analyze as supply_analyze, obv_series
from stockai.technicals import analyze as tech_analyze, rsi, sma


def bars_from_closes(closes, volumes=None):
    volumes = volumes or [1000] * len(closes)
    return [
        {"date": f"d{i}", "open": c, "high": c * 1.01, "low": c * 0.99,
         "close": c, "volume": float(v)}
        for i, (c, v) in enumerate(zip(closes, volumes))
    ]


def test_sma():
    assert sma([1, 2, 3, 4, 5], 5) == 3.0
    assert sma([1, 2], 5) is None


def test_rsi_extremes():
    rising = [float(i) for i in range(1, 40)]
    assert rsi(rising) == 100.0
    flat = [10.0] * 40
    assert rsi(flat) is None or 0 <= rsi(flat) <= 100


def test_technicals_uptrend():
    closes = [100 + i * 0.5 for i in range(260)]
    t = tech_analyze(bars_from_closes(closes))
    assert t["trend_score"] >= 3
    assert t["price"] > t["sma200"]
    assert t["position_52w"] > 0.9


def test_obv_direction():
    closes = [10, 11, 12, 11, 12, 13]
    bars = bars_from_closes(closes, [100, 200, 300, 50, 400, 500])
    obv = obv_series(bars)
    assert obv == [0.0, 200, 500, 450, 850, 1350]


def test_supply_signals():
    closes = [100 + (i % 7) for i in range(130)]
    volumes = [1000 + i * 10 for i in range(130)]
    s = supply_analyze(bars_from_closes(closes, volumes))
    assert s["volume_avg20"] is not None
    assert s["volume_profile_top_zone"]["share"] > 0
    si = [{"settlement_date": "2026-11-13", "shares_short": 110.0,
           "avg_daily_volume": 50.0, "days_to_cover": 2.2},
          {"settlement_date": "2026-10-30", "shares_short": 100.0,
           "avg_daily_volume": 50.0, "days_to_cover": 2.0}]
    s2 = supply_analyze(bars_from_closes(closes, volumes), si)
    assert abs(s2["short_interest"]["change_vs_prev"] - 0.10) < 1e-9
