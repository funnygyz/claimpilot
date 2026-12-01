"""把工单、时间线、订单压成扁平事实字典（键为 `域.字段`）。

取不到的字段一律 None，求值结果为 unknown，不默认成 0/False。
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterable

# 事实字段清单（规则条件只能引用这些键；新增字段必须同步这里和 docs）
FACT_KEYS: tuple[str, ...] = (
    "timeline.paid_at",
    "timeline.shipped_at",
    "timeline.delivered_at",
    "timeline.dispute_at",
    "timeline.hours_paid_to_ship",
    "timeline.hours_ship_to_deliver",
    "timeline.days_since_delivered",
    "timeline.is_delivered",
    "timeline.days_since_return_received",
    "timeline.days_since_refund_approved",
    "order.goods_total",
    "order.freight_total",
    "order.paid_total",
    "order.discount_total",
    "order.cash_paid",
    "order.item_count",
    "order.currency",
    "order.platform",
    "order.country",
    "order.seller_id",
    "order.is_durable",
    "order.is_digital",
    "order.is_cross_border",
    "category.id",
    "category.blocked_types",
    "complaint.type",
    "complaint.demand",
    "complaint.evidence",
    "complaint.seller_fault",
    "buyer.lang",
    "buyer.refund_count_90d",
    "buyer.return_attempts",
    "context.as_of",
)


def _parse(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hours(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start).total_seconds() / 3600, 2)


def _days(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start).total_seconds() / 86400, 2)


def build_facts(
    *,
    ticket: dict,
    timeline_events: Iterable[dict],
    order: dict | None = None,
    complaint: dict | None = None,
    buyer: dict | None = None,
    category: dict | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """构建事实字典。

    ticket:  {ticket_no, platform, country, opened_at}
    timeline_events: [{event_type, occurred_at}]
    order:   {goods_total, freight_total, paid_total, discount_total, item_count,
              currency, seller_id, is_durable, is_digital, is_cross_border}
    complaint: {type, demand, evidence, seller_fault}
    buyer:   {lang, refund_count_90d, return_attempts}
    """
    events: dict[str, datetime | None] = {}
    for ev in timeline_events or []:
        t = ev.get("event_type")
        if t and t not in events:
            events[t] = _parse(ev.get("occurred_at"))

    paid = events.get("paid")
    shipped = events.get("shipped")
    delivered = events.get("delivered")
    dispute = events.get("dispute_opened") or _parse(ticket.get("opened_at"))
    ref = as_of or dispute or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    order = order or {}
    complaint = complaint or {}
    buyer = buyer or {}
    category = category or {}
    goods = Decimal(str(order.get("goods_total") or 0))
    freight = Decimal(str(order.get("freight_total") or 0))
    paid_total = Decimal(str(order.get("paid_total") or 0))
    discount = Decimal(str(order.get("discount_total") or 0))

    facts: dict[str, Any] = {
        "timeline.paid_at": paid.isoformat() if paid else None,
        "timeline.shipped_at": shipped.isoformat() if shipped else None,
        "timeline.delivered_at": delivered.isoformat() if delivered else None,
        "timeline.dispute_at": dispute.isoformat() if dispute else None,
        "timeline.hours_paid_to_ship": _hours(paid, shipped),
        "timeline.hours_ship_to_deliver": _hours(shipped, delivered),
        "timeline.days_since_delivered": _days(delivered, ref),
        "timeline.is_delivered": delivered is not None,
        "timeline.days_since_return_received": order.get("days_since_return_received"),
        "timeline.days_since_refund_approved": order.get("days_since_refund_approved"),
        "order.goods_total": str(goods),
        "order.freight_total": str(freight),
        "order.paid_total": str(paid_total),
        "order.discount_total": str(discount),
        "order.cash_paid": str(paid_total - discount),
        "order.item_count": order.get("item_count"),
        "order.currency": order.get("currency") or "BRL",
        "order.platform": ticket.get("platform"),
        "order.country": ticket.get("country"),
        "order.seller_id": order.get("seller_id"),
        "order.is_durable": order.get("is_durable"),
        "order.is_digital": order.get("is_digital"),
        "order.is_cross_border": order.get("is_cross_border"),
        "category.id": category.get("id"),
        "category.blocked_types": category.get("blocked_types") or [],
        "complaint.type": complaint.get("type"),
        "complaint.demand": complaint.get("demand"),
        "complaint.evidence": complaint.get("evidence"),
        "complaint.seller_fault": complaint.get("seller_fault"),
        "buyer.lang": buyer.get("lang"),
        "buyer.refund_count_90d": buyer.get("refund_count_90d"),
        "buyer.return_attempts": buyer.get("return_attempts"),
        "context.as_of": ref.isoformat(),
    }
    return facts


def missing_keys(facts: dict[str, Any]) -> list[str]:
    """值为 None 的事实（判定时会变成 unknown）。"""
    return [k for k in FACT_KEYS if facts.get(k) is None]
