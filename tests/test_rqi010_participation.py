import pytest
from services.leadership_participation import participation


def row(i, r=110, os=1_000_000, price=1, v=10, name="Issuer"):
    return dict(symbol=str(i), rsi=r, shares_os=os, price=price, volume=v,
                fullname=name, currency_code="USD", sector_name="FINANCE", industry_group_name="BANKING")


def test_industry_cells_preserve_denominators_and_capitalization():
    rows = [row(1, 120, 10**9, 10), dict(row(2, 110, 10**9, 30), industry_group_name="INSURANCE"),
            row(3, 90, 10**9, 20), row(4, 80, 0)]
    a = participation(rows, rows[:2], "N", "2026-12-18")
    bank, insurance = a["sector_industry_v1"]
    assert (bank["industry_group"], bank["eligible"], bank["hits"]) == ("BANKING", 2, 1)
    assert bank["rsi_cap_cents"] / bank["cap_cents"] == 100
    assert insurance["hits"] == 1
    assert bank["eligible"] + insurance["eligible"] == a["weighted_n"] == 3
    assert a["eligible"] == 4


def test_tsx_fractional_cent_capitalizations():
    from decimal import Decimal
    rows = [dict(row(1, 120, 1000001, Decimal("0.355")), currency_code="CAD"),
            dict(row(2, 80, 123457, Decimal("0.0450")), currency_code="CAD")]
    a = participation(rows, rows[:1], "T", "2026-12-18")
    cell, = a["sector_industry_v1"]
    assert cell["cap_cents"] == 35500036 + 555557
    assert cell["rsi_cap_cents"] == 35500036 * 120 + 555557 * 80
    assert a["mean_rsi_x100"]["trading_value"] == 11550
    # At small weights, rounding only the cells would change the reported RSI.
    tiny = [dict(r, shares_os=1) for r in rows]
    b = participation(tiny, tiny[:1], "T", "2026-12-18")
    assert b["mean_rsi_x100"]["capitalization"] == round(100*(36*120+5*80)/41)


def test_uncapped_and_boundary():
    rows = [row(i) for i in range(60)] + [row(60,100), row(61,0)]
    a = participation(rows, rows[:50], "N", "2026-12-18")
    assert (a["eligible"], a["at_or_above_100"], a["at_100"]) == (62,61,1)
    assert a["bands"]["below_2b"]["ranked"] == 50


def test_matched_size_and_weighting():
    rows = [row(1,120,10**9,10,0), row(2,80,10**9,2), row(3,50,0)]
    a = participation(rows, rows[:1], "Q", "2026-12-18")
    assert a["mean_rsi_x100"] == dict(equal=10000, capitalization=11333, trading_value=8000)
    assert a["missing_weight_inputs"] == 1
    assert a["bands"]["at_least_10b"]["eligible"] == 1
    assert a["bands"]["2b_to_below_10b"]["eligible"] == 1


def test_tsx_receipt_excluded_only_from_weights_and_bands():
    rows = [dict(row(1,name="Example CDR (CAD Hedged)"), currency_code="CAD")]
    a = participation(rows, rows, "T", "2026-12-18")
    assert a["eligible"] == a["excluded_tsx_cdr_name"] == 1
    assert not any(a["mean_rsi_x100"].values())
    assert a["weighted_n"] == 0


def test_reject_inconsistent_or_duplicate_rankings():
    with pytest.raises(ValueError):
        participation([row(1)], [], "N", "2026-12-18")
    with pytest.raises(ValueError):
        participation([row(1)]*2, [row(1)]*2, "N", "2026-12-18")


def test_paid_route_additive_exact_screen_only(monkeypatch):
    from unittest.mock import MagicMock
    from routers import leadership
    engine = MagicMock()
    monkeypatch.setattr(leadership, "get_engine", lambda: engine)
    execute = engine.connect.return_value.__enter__.return_value.execute
    rows = [row(i) for i in range(53)]
    ranked, buckets, population = MagicMock(), MagicMock(), MagicMock()
    ranked.mappings.return_value.all.return_value = rows[:50]
    buckets.mappings.return_value.all.return_value = []
    population.mappings.return_value = iter(rows)
    execute.side_effect = [ranked, buckets, buckets, ranked, buckets, buckets, population]
    def call(rsi):
        return leadership.leadership_summary_latest(
            MagicMock(), exchange="N", weekdate="2026-12-18", type="CS",
            min_rsi=rsi, min_mt_cnt=1, limit_overall=50, limit_bucket=20)
    assert "participation_v1" not in call(110)
    assert execute.call_count == 3
    result = call(100)
    assert execute.call_count == 7
    assert result["participation_v1"]["eligible"] == 53
    assert len(result["overall_leaders"]) == 50
    for failure in (RuntimeError("unavailable"), [row(None)]):
        broken = MagicMock()
        broken.mappings.return_value = iter([] if isinstance(failure, Exception) else failure)
        execute.side_effect = [ranked, buckets, buckets, failure if isinstance(failure, Exception) else broken]
        fallback = call(100)
        assert "participation_v1" not in fallback
        assert fallback["overall_leaders"] == rows[:50]


def test_fixed_cad_boundaries_and_driver_types():
    from decimal import Decimal
    rows = [dict(row(i, Decimal("100"), 1_000_000.0, Decimal(p), 20.0,
                     name="ACDR Holdings"), currency_code="CAD")
            for i, p in enumerate(("2885.19", "2885.20", "14425.99", "14426.00"))]
    a = participation(rows, rows, "T", "2026-12-18")
    assert a["local_per_usd"] == "1.4426"
    assert [b["eligible"] for b in a["bands"].values()] == [1, 2, 1]
    assert participation(rows, rows, "T", "2026-12-11")["fx_reference"] is None
    assert participation(rows, rows, "T", "2027-01-08")["bands"] == a["bands"]
    with pytest.raises(ValueError):
        participation([dict(rows[0], rsi=100.1)], rows[:1], "T", "2026-12-18")
