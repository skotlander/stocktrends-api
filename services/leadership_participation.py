"""Uncapped participation for the N/Q/T common-stock RSI 100 screen."""
from decimal import Decimal, ROUND_HALF_UP
import re

# Fixed cutoffs from the Bank of Canada FXUSDCAD observation on 2026-12-18.
# Keep later weeks comparable without a live FX request or backdating the rate.
REFERENCE = "2026-12-18"


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("invalid numeric field")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("non-finite numeric field")
    return number

POPULATION_SQL = """
SELECT d.symbol, d.rsi, d.mt_cnt, d.price, d.shares_os, d.volume,
       d.currency_code, d.fullname, s.sector_name, s.industry_group_name
FROM st_data d
JOIN st_listsectorsandindustries s ON s.industry_code = d.industry_id
WHERE d.weekdate = :weekdate AND d.exchange = :exchange AND d.type = 'CS'
  AND d.rsi IS NOT NULL AND d.mt_cnt >= 1 AND s.sector_name IS NOT NULL
ORDER BY d.rsi DESC, d.mt_cnt DESC, d.symbol ASC
"""


def participation(rows, ranked, exchange, weekdate):
    """Consume the complete ordered screen, preserving the ranked list separately."""
    currency = {"N": "USD", "Q": "USD", "T": "CAD"}[exchange]
    reference = REFERENCE if str(weekdate) >= REFERENCE else None
    factor = Decimal("1.4426") if reference and exchange == "T" else Decimal(1)
    bands = {k: [0, 0, 0] for k in ("below_2b", "2b_to_below_10b", "at_least_10b")}
    seen = set()
    cells = {}
    qualified = equal = zeros = excluded_receipts = missing = 0
    sums = [Decimal(0)] * 5
    for row in rows:
        symbol, rsi = row["symbol"], _number(row["rsi"])
        if not isinstance(symbol, str) or not symbol.strip() or symbol in seen or rsi != int(rsi) or rsi < 0:
            raise ValueError("invalid leadership observation")
        rsi = int(rsi)
        zeros += rsi == 0
        seen.add(symbol)
        passes = rsi >= 100
        top = passes and len(seen) <= 50
        if top and (len(ranked) < len(seen) or ranked[len(seen)-1]["symbol"] != symbol):
            raise ValueError("ranked population mismatch")
        qualified += passes
        equal += rsi == 100
        if exchange == "T" and re.search(r"(?<![A-Z0-9])CDR(?![A-Z0-9])", (row["fullname"] or "").upper()):
            excluded_receipts += 1
            continue
        price, shares, volume = row["price"], row["shares_os"], row["volume"]
        if (row["currency_code"] != currency or not price or price < 0 or not shares
                or shares < 0 or volume is None or volume < 0):
            missing += 1
            continue
        cap = _number(price) * _number(shares)
        # Same stored volume scale for every row, so it cancels in the mean.
        value = _number(price) * _number(volume)
        band_id = ("below_2b" if cap < 2_000_000_000 * factor else
                   "2b_to_below_10b" if cap < 10_000_000_000 * factor else "at_least_10b")
        band = bands[band_id]
        sector = (row["sector_name"] or "").strip() or "UNCLASSIFIED"
        industry = (row["industry_group_name"] or "").strip() or "UNCLASSIFIED"
        # Each covered listing belongs to exactly one cell. The agent can
        # regroup sums without averaging rounded means or requesting issuers.
        key = (sector, industry, band_id)
        cell = cells.setdefault(key, dict(sector=sector, industry_group=industry, band=band_id,
                                         eligible=0, hits=0, cap_cents=0, rsi_cap_cents=0))
        # Keep full price precision for bands and trading value. Round each
        # capitalization once so regrouping cells exactly reproduces the mean.
        cents = int((cap * 100).to_integral_value(rounding=ROUND_HALF_UP))
        if cents <= 0:
            raise ValueError("invalid capitalization precision")
        cell["eligible"] += 1
        cell["hits"] += int(passes)
        cell["cap_cents"] += cents
        cell["rsi_cap_cents"] += cents * rsi
        band[0] += 1
        band[1] += passes
        band[2] += top
        for i, x in enumerate((rsi, cents*rsi, cents, value*rsi, value)):
            sums[i] += x
    if len(ranked) != min(50, qualified):
        raise ValueError("incomplete leadership ranking")
    n = len(seen) - missing - excluded_receipts
    def mean(num, den):
        return int(round(num * 100 / den)) if den else None
    return {
        "version": "rsi-participation/1", "exchange": exchange, "weekdate": str(weekdate),
        "eligible": len(seen), "at_or_above_100": qualified, "at_100": equal,
        "at_zero": zeros, "fx_reference": reference, "local_per_usd": str(factor) if reference else None,
        "currency": currency, "excluded_tsx_cdr_name": excluded_receipts,
        "missing_weight_inputs": missing, "weighted_n": n,
        "sector_industry_v1": [cells[key] for key in sorted(cells)],
        "bands": {k: dict(eligible=a, at_or_above_100=b, ranked=c)
                  for k, (a, b, c) in bands.items()},
        "mean_rsi_x100": {"equal": mean(sums[0], n), "capitalization": mean(sums[1], sums[2]),
                          "trading_value": mean(sums[3], sums[4])},
    }
