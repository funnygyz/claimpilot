"""转人工规则：什么情况下创建复核任务。

只有 `route == "manual"` 才建任务；同一个工单同时只保留一个未完成任务。
"""
from __future__ import annotations

from apps.review.models import ReviewTask


def _reason(payload: dict) -> str:
    complaint = payload.get("complaint") or {}
    verdict = payload.get("verdict") or {}
    if complaint.get("injection_suspected"):
        return ReviewTask.Reason.INJECTION_SUSPECTED
    if verdict.get("status") == "unknown":
        return ReviewTask.Reason.UNKNOWN
    if complaint.get("category_exception"):
        return ReviewTask.Reason.CATEGORY_EXCEPTION
    if float(payload.get("refund", {}).get("amount") or 0) >= 500:
        return ReviewTask.Reason.AMOUNT_THRESHOLD
    return ReviewTask.Reason.LOW_CONFIDENCE


def ensure_review_task(ticket, payload: dict) -> ReviewTask | None:
    """按判定结果创建/复用复核任务；不需要人工时返回 None（不关闭已有任务）。"""
    if payload.get("route") != "manual":
        return None

    existing = (
        ReviewTask.objects.filter(
            ticket=ticket,
            status__in=[ReviewTask.Status.PENDING, ReviewTask.Status.IN_PROGRESS],
        )
        .order_by("-id")
        .first()
    )
    if existing:
        return existing

    return ReviewTask.objects.create(
        ticket=ticket,
        reason=_reason(payload),
        status=ReviewTask.Status.PENDING,
    )
