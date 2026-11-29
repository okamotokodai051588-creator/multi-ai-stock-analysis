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
    data_pack = orchestrator.build_data_pack(financials)
    result = orchestrator.run_analysis(data_pack)
    path = report.save(result)
    print(f"Report saved: {path}")
    print(f"Consensus targets: {result['consensus_targets']}")
    print(f"Providers used: {result['providers']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
