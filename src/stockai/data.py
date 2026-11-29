"""Free data layer: SEC EDGAR for fundamentals, Stooq for prices.

- SEC EDGAR company facts (data.sec.gov) is free and needs no key, but the
  SEC requires a descriptive User-Agent that includes an email address and
  allows at most 10 requests per second.
- Stooq serves free daily price CSVs without a key.
No paid service is used anywhere in this module.
"""

from __future__ import annotations

import csv
import io
import json
import os
import time
import urllib.request

from .quant import Financials

_EDGAR = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
_TICKERS = "https://www.sec.gov/files/company_tickers.json"
_STOOQ = "https://stooq.com/q/d/l/?s={ticker}.us&i=d"

_last_edgar_call = 0.0


def _get(url: str, user_agent: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def edgar_user_agent() -> str:
    ua = os.environ.get("EDGAR_USER_AGENT", "")
    if "@" not in ua:
        raise RuntimeError(
            "Set EDGAR_USER_AGENT to a descriptive string with an email, "
            "for example 'my-stock-research you@example.com'. "
            "The SEC returns 403 without one."
        )
    return ua


def cik_for_ticker(ticker: str, user_agent: str) -> int:
    data = json.loads(_get(_TICKERS, user_agent))
    for row in data.values():
        if row["ticker"].upper() == ticker.upper():
            return int(row["cik_str"])
    raise ValueError(f"Ticker not found in SEC registry: {ticker}")


def _annual_series(facts: dict, tags: list[str], unit: str = "USD") -> list[float]:
    """Annual (10-K, ~365 day) values for the first matching XBRL tag,
    merged across tags by period end date, oldest to newest."""
    by_end: dict[str, float] = {}
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    for tag in tags:
        for item in us_gaap.get(tag, {}).get("units", {}).get(unit, []):
            if item.get("form") != "10-K":
                continue
            start, end = item.get("start"), item.get("end")
            if not start or not end:
                continue
            from datetime import date

            days = (date.fromisoformat(end) - date.fromisoformat(start)).days
            if 300 <= days <= 400:
                by_end[end] = float(item["val"])
    return [by_end[k] for k in sorted(by_end)]


def _instant_latest(facts: dict, tags: list[str], unit: str = "USD") -> float | None:
    """Latest balance-sheet (point-in-time) value across the given tags.
    Instant facts carry no start date, so the duration filter used for
    income-statement series would drop them all."""
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    best_end, best_val = "", None
    for tag in tags:
        for item in us_gaap.get(tag, {}).get("units", {}).get(unit, []):
            if item.get("form") != "10-K" or item.get("start"):
                continue
            if item["end"] > best_end:
                best_end, best_val = item["end"], float(item["val"])
    return best_val


def fetch_financials(ticker: str) -> Financials:
    global _last_edgar_call
    ua = edgar_user_agent()
    wait = 0.11 - (time.time() - _last_edgar_call)
    if wait > 0:
        time.sleep(wait)
    cik = cik_for_ticker(ticker, ua)
    _last_edgar_call = time.time()
    facts = json.loads(_get(_EDGAR.format(cik=cik), ua))

    revenue = _annual_series(
        facts,
        ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    )
    eps = _annual_series(facts, ["EarningsPerShareDiluted"], unit="USD/shares")
    op_cf = _annual_series(facts, ["NetCashProvidedByUsedInOperatingActivities"])
    capex = _annual_series(
        facts, ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"]
    )
    fcf = [o - c for o, c in zip(op_cf, capex)] if op_cf and capex else []
    debt_noncurrent = _instant_latest(facts, ["LongTermDebtNoncurrent", "LongTermDebt"]) or 0.0
    debt_current = _instant_latest(facts, ["LongTermDebtCurrent", "DebtCurrent"]) or 0.0
    cash_val = _instant_latest(
        facts, ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsAndShortTermInvestments"]
    ) or 0.0
    shares = _annual_series(
        facts, ["WeightedAverageNumberOfDilutedSharesOutstanding"], unit="shares"
    )
    oi = _annual_series(facts, ["OperatingIncomeLoss"])
    da = _annual_series(
        facts, ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization"]
    )
    ebitda = (oi[-1] + da[-1]) if oi and da else None

    price = fetch_price(ticker)
    return Financials(
        ticker=ticker.upper(),
        price=price,
        shares_outstanding=shares[-1] if shares else 0.0,
        revenue=revenue,
        eps=eps,
        free_cash_flow=fcf,
        ebitda=ebitda,
        total_debt=debt_noncurrent + debt_current,
        cash=cash_val,
    )


def fetch_price(ticker: str) -> float:
    """Latest close from Stooq's free CSV."""
    url = _STOOQ.format(ticker=ticker.lower())
    req = urllib.request.Request(url, headers={"User-Agent": "stockai research"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read().decode()
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError(f"No price data from Stooq for {ticker}")
    return float(rows[-1]["Close"])


_NASDAQ = "https://api.nasdaq.com/api/quote/{ticker}/{endpoint}?assetclass=stocks"
_BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
)


def _nasdaq_json(ticker: str, endpoint: str, extra: str = "") -> dict:
    url = _NASDAQ.format(ticker=ticker.upper(), endpoint=endpoint) + extra
    req = urllib.request.Request(
        url, headers={"User-Agent": _BROWSER_UA, "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def _money(text: str) -> float:
    return float(text.replace("$", "").replace(",", ""))


def fetch_price_history(ticker: str, days: int = 500) -> list[dict]:
    """Daily OHLCV bars, oldest to newest, from Nasdaq's free endpoint
    (Stooq carries the same fields and stays the fallback in docs).
    About 500 calendar days covers the 200-day SMA and the 52-week range."""
    from datetime import date, timedelta

    fromdate = (date.today() - timedelta(days=days)).isoformat()  # Nasdaq wants YYYY-MM-DD
    data = _nasdaq_json(ticker, "historical", f"&fromdate={fromdate}&limit=9999")
    rows = data["data"]["tradesTable"]["rows"]
    bars = []
    for row in reversed(rows):  # Nasdaq returns newest first
        bars.append(
            {
                "date": row["date"],
                "open": _money(row["open"]),
                "high": _money(row["high"]),
                "low": _money(row["low"]),
                "close": _money(row["close"]),
                "volume": float(row["volume"].replace(",", "")),
            }
        )
    return bars


def fetch_short_interest(ticker: str) -> list[dict]:
    """Short interest settlements, newest first (Nasdaq, free endpoint)."""
    data = _nasdaq_json(ticker, "short-interest")
    rows = data["data"]["shortInterestTable"]["rows"]
    out = []
    for row in rows:
        out.append(
            {
                "settlement_date": row["settlementDate"],
                "shares_short": float(row["interest"].replace(",", "")),
                "avg_daily_volume": float(row["avgDailyShareVolume"].replace(",", "")),
                "days_to_cover": float(row["daysToCover"]),
            }
        )
    return out
