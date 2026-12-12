from decimal import Decimal

from services.weekly_reporter_sandbox import next_usage


def charge(row, timestamp=100.0, month=202612):
    return next_usage(
        row, timestamp=timestamp, month_key=month, monthly_quota=3, rate=Decimal("2.00"), burst=2,
    )


def test_burst_and_refill_share_account_usage():
    first = charge(dict(month_key=202612, request_count=0, tokens=2, updated_at=100.0))
    second = charge(first)
    assert second["request_count"] == 2
    assert charge(second, timestamp=100.49) is None
    third = charge(second, timestamp=100.5)
    assert third["request_count"] == 3
    assert charge(third, timestamp=110.0) is None


def test_month_reset_does_not_refill_rate_limit():
    row = dict(month_key=202611, request_count=3, tokens=0, updated_at=100.0)
    assert charge(row) is None
    next_month = charge(row, timestamp=100.5)
    assert next_month["request_count"] == 1
    assert next_month["month_key"] == 202612


def test_older_concurrent_request_cannot_backdate_usage():
    row = dict(month_key=202612, request_count=2, tokens=1, updated_at=101.0)
    assert charge(row)["updated_at"] == 101.0
