"""时间线重建的单测 —— 判定链路的第一个纯函数，先把行为锁死。"""
from datetime import datetime, timedelta, timezone

import pytest

from apps.tickets.services.timeline import build_timeline

T0 = datetime(2025, 3, 1, 8, 0, tzinfo=timezone.utc)


def h(n: float) -> datetime:
    return T0 + timedelta(hours=n)


def test_normal_flow_durations_and_events():
    result = build_timeline(
        {"paid": h(0), "shipped": h(24), "delivered": h(72), "dispute_opened": h(96)}
    )
    assert [e["event_type"] for e in result.events] == [
        "paid",
        "shipped",
        "delivered",
        "dispute_opened",
    ]
    assert result.durations_hours["paid_to_shipped"] == 24.0
    assert result.durations_hours["shipped_to_delivered"] == 48.0
    assert result.durations_hours["paid_to_delivered"] == 72.0
    assert result.anomalies == []
    assert result.is_complete is True
    assert result.window["within_return_window"] is True
    assert result.window["days_since_delivery"] == 1.0


def test_missing_events_are_marked_not_guessed():
    result = build_timeline({"paid": h(0)})
    assert "missing:shipped" in result.anomalies
    assert "missing:delivered" in result.anomalies
    assert result.is_complete is False
    assert result.window["within_return_window"] is None


def test_late_ship_uses_sla():
    ok = build_timeline({"paid": h(0), "shipped": h(47), "delivered": h(80)})
    late = build_timeline({"paid": h(0), "shipped": h(49), "delivered": h(80)})
    assert "late_ship" not in ok.anomalies
    assert "late_ship" in late.anomalies


def test_late_delivery_against_estimated_date():
    result = build_timeline(
        {"paid": h(0), "shipped": h(10), "delivered": h(200)},
        expected_delivery=h(150),
    )
    assert "late_delivery" in result.anomalies


def test_dispute_before_delivery_is_anomaly():
    result = build_timeline(
        {"paid": h(0), "shipped": h(10), "delivered": h(100), "dispute_opened": h(50)}
    )
    assert "dispute_before_delivery" in result.anomalies
    assert result.window["days_since_delivery"] < 0
    assert result.window["within_return_window"] is True


def test_return_window_boundary():
    inside = build_timeline(
        {"paid": h(0), "shipped": h(10), "delivered": h(100), "dispute_opened": h(100 + 24 * 7)}
    )
    outside = build_timeline(
        {"paid": h(0), "shipped": h(10), "delivered": h(100),
         "dispute_opened": h(100 + 24 * 7 + 1)}
    )
    assert inside.window["within_return_window"] is True
    assert outside.window["within_return_window"] is False


def test_naive_datetime_is_treated_as_utc():
    naive = datetime(2025, 3, 1, 8, 0)
    result = build_timeline(
        {"paid": naive, "shipped": naive + timedelta(hours=2),
         "delivered": naive + timedelta(hours=5)}
    )
    assert result.durations_hours["paid_to_shipped"] == 2.0
    assert pytest.approx(result.durations_hours["paid_to_delivered"]) == 5.0
