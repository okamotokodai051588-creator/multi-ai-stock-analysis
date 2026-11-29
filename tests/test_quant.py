import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stockai.quant import Financials, cagr, consensus, metrics, scenario_targets


def sample() -> Financials:
    return Financials(
        ticker="TEST",
        price=100.0,
        shares_outstanding=1_000_000_000,
        revenue=[80e9, 90e9, 100e9],
        eps=[4.0, 4.5, 5.0],
        free_cash_flow=[16e9, 18e9, 20e9],
        ebitda=30e9,
        total_debt=10e9,
        cash=5e9,
    )


def test_metrics():
    m = metrics(sample())
    assert m["per"] == 20.0
    assert abs(m["psr"] - 1.0) < 1e-9
    assert abs(m["fcf_margin"] - 0.2) < 1e-9
    assert abs(m["net_debt_to_ebitda"] - (5e9 / 30e9)) < 1e-9


def test_cagr():
    assert abs(cagr([100.0, 110.0, 121.0]) - 0.10) < 1e-9
    assert cagr([100.0]) is None


def test_scenarios_ordered():
    f = sample()
    t = scenario_targets(f, metrics(f))
    assert t["bull"] > t["base"] > t["bear"] > 0


def test_consensus_median():
    c = consensus(
        {
            "a": {"bull": 10, "base": 5, "bear": 1},
            "b": {"bull": 20, "base": 9, "bear": 3},
            "c": {"bull": 30, "base": 7, "bear": 2},
        }
    )
    assert c == {"bull": 20, "base": 7, "bear": 2}
