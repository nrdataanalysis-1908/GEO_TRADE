from datetime import datetime, timezone

from src.ingestion.market_ingestion import utc_bounds


def test_h1_date_bounds_follow_brasilia_calendar_day():
    start, end = utc_bounds("2026-12-15")

    assert start == datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
