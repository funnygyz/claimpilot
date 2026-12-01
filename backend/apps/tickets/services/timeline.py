"""把订单时间戳整理成事件序列和时长指标，纯函数。

缺失事件记 `missing:*`，不猜时间；统一按 UTC 做差。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# 事件类型的标准名（与 biz_timeline_event.event_type 对齐）
EVENT_TYPES = ("paid", "shipped", "delivered", "dispute_opened")


@dataclass
class TimelineResult:
    events: list[dict] = field(default_factory=list)
    durations_hours: dict[str, float] = field(default_factory=dict)
    anomalies: list[str] = field(default_factory=list)
    window: dict = field(default_factory=dict)

    @property
    def is_complete(self) -> bool:
        return not any(a.startswith("missing:") for a in self.anomalies)


def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hours(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start).total_seconds() / 3600, 2)


def build_timeline(
    raw: dict[str, datetime | None],
    *,
    sla_ship_hours: float = 48.0,
    return_window_days: float = 7.0,
    expected_delivery: datetime | None = None,
) -> TimelineResult:
    """从原始时间戳构建时间线。

    raw 的键为 EVENT_TYPES 中的名字，值为 datetime 或 None。
    """
    result = TimelineResult()
    stamps = {k: _to_utc(v) for k, v in raw.items() if k in EVENT_TYPES}

    # 1. 事件序列（只保留有时间点的，按时间排序）
    for name in EVENT_TYPES:
        ts = stamps.get(name)
        if ts is not None:
            result.events.append({"event_type": name, "occurred_at": ts, "source": "order"})

    # 2. 缺失事件：显式标记，不推测
    for name in ("paid", "shipped", "delivered"):
        if stamps.get(name) is None:
            result.anomalies.append(f"missing:{name}")

    # 3. 时长（小时）
    paid, shipped, delivered = stamps.get("paid"), stamps.get("shipped"), stamps.get("delivered")
    result.durations_hours = {
        "paid_to_shipped": _hours(paid, shipped),
        "shipped_to_delivered": _hours(shipped, delivered),
        "paid_to_delivered": _hours(paid, delivered),
    }
    result.durations_hours = {k: v for k, v in result.durations_hours.items() if v is not None}

    # 4. 时效异常
    ship_hours = result.durations_hours.get("paid_to_shipped")
    if ship_hours is not None and ship_hours > sla_ship_hours:
        result.anomalies.append("late_ship")

    expected = _to_utc(expected_delivery)
    if delivered is not None and expected is not None and delivered > expected:
        result.anomalies.append("late_delivery")

    # 5. 售后窗口（以妥投为起算点）
    dispute = stamps.get("dispute_opened")
    window: dict = {"return_window_days": return_window_days}
    if delivered is not None and dispute is not None:
        days_since = round((dispute - delivered).total_seconds() / 86400, 2)
        window["days_since_delivery"] = days_since
        window["within_return_window"] = days_since <= return_window_days
        if days_since < 0:
            result.anomalies.append("dispute_before_delivery")
    else:
        window["within_return_window"] = None

    result.window = window
    # 事件去重 + 保序
    result.events.sort(key=lambda e: e["occurred_at"])
    return result
