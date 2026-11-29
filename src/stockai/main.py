"""CLI: python -m stockai.main AAPL"""

from __future__ import annotations

import sys

from . import data, orchestrator, report


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m stockai.main <TICKER>", file=sys.stderr)
        return 2
    ticker = argv[1].upper()
    financials = data.fetch_financials(ticker)
    try:
        bars = data.fetch_price_history(ticker)
        short_interest = data.fetch_short_interest(ticker)
    except Exception as exc:  # technicals are additive; never block the report
        print(f"price history unavailable, continuing without it: {exc}", file=sys.stderr)
        bars, short_interest = None, None
    data_pack = orchestrator.build_data_pack(financials, bars, short_interest)
    result = orchestrator.run_analysis(data_pack)
    path = report.save(result)
    print(f"Report saved: {path}")
    print(f"Consensus targets: {result['consensus_targets']}")
    print(f"Providers used: {result['providers']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
