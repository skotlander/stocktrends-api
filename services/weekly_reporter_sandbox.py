"""Enforce the included Sandbox plan across all keys on one account."""

import os
from datetime import datetime, timezone

from sqlalchemy import text

SANDBOX_STATUS = "weekly_reporter"
ENABLED = os.getenv("WEEKLY_REPORTER_SANDBOX_ENABLED", "false").lower() == "true"


def next_usage(row, *, timestamp, month_key, monthly_quota, rate, burst):
    count = row["request_count"] if row["month_key"] == month_key else 0
    updated_at = max(timestamp, row["updated_at"])
    tokens = min(burst, row["tokens"] + (updated_at - row["updated_at"]) * float(rate))
    if count >= monthly_quota or tokens < 1:
        return None
    return {"month_key": month_key, "request_count": count + 1, "tokens": tokens - 1,
            "updated_at": updated_at}


def authorize_sandbox(conn, subscription_id, customer_id, *, charge=True):
    if not ENABLED:
        return 403, "Weekly Reporter Sandbox access is unavailable"

    # Use the database clock for both the UTC month boundary and the shared bucket.
    timestamp = float(conn.scalar(text(
        "SELECT TIMESTAMPDIFF(MICROSECOND, '1970-01-01 00:00:00', UTC_TIMESTAMP(6)) / 1000000"
    )))
    period = conn.execute(text("""
        SELECT p.monthly_quota, p.rate_limit_rps, p.burst_limit
        FROM api_subscriptions AS s
        JOIN api_customers AS c ON c.id = s.customer_id
        JOIN api_plans AS p ON p.id = s.plan_id
        WHERE s.id = :subscription_id AND c.id = :customer_id AND c.status = 'active'
          AND s.status = 'weekly_reporter' AND s.stripe_subscription_id IS NULL
          AND p.code = 'sandbox' AND p.active = 1
          AND p.monthly_quota > 0 AND p.rate_limit_rps > 0 AND p.burst_limit > 0
          AND EXISTS (
              SELECT 1 FROM weekly_reporter_sandbox_periods AS w
              WHERE w.customer_id = c.id AND w.verified_until > :now
                AND (w.starts_at IS NULL OR w.starts_at <= :now) AND w.ends_at > :now
          )
    """), {"subscription_id": subscription_id, "customer_id": customer_id,
           "now": int(timestamp)}).mappings().first()
    if period is None:
        return 403, "Weekly Reporter Sandbox access is unavailable"
    if not charge:
        return None

    now = datetime.fromtimestamp(timestamp, timezone.utc)
    month_key = now.year * 100 + now.month
    row = conn.execute(text("""
        SELECT month_key, request_count, tokens, updated_at
        FROM weekly_reporter_sandbox_usage WHERE subscription_id = :subscription_id
        FOR UPDATE
    """), {"subscription_id": subscription_id}).mappings().first()
    if row is None:
        return 503, "Sandbox usage accounting is unavailable"
    # Another request may have already charged a new month while this one waited.
    if row["month_key"] > month_key:
        month_key = row["month_key"]
    usage = next_usage(
        row, timestamp=timestamp, month_key=month_key, monthly_quota=period["monthly_quota"],
        rate=period["rate_limit_rps"], burst=period["burst_limit"],
    )
    if usage is None:
        return 429, "Sandbox request limit reached"
    conn.execute(text("""
        UPDATE weekly_reporter_sandbox_usage
        SET month_key = :month_key, request_count = :request_count,
            tokens = :tokens, updated_at = :updated_at
        WHERE subscription_id = :subscription_id
    """), {"subscription_id": subscription_id, **usage})
    return None
