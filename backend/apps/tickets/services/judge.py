"""调用 AI 服务判定并写 `biz_verdict`（Django → FastAPI 的唯一出口）。

按工单幂等；AI 不可用时抛 JudgeServiceError，由视图转 503。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from apps.tickets.models import Ticket, Verdict


class JudgeServiceError(RuntimeError):
    """AI 服务调用失败。"""


def fetch_judgment(ticket_id: int, assume: dict | None = None) -> dict:
    """POST /ai/judge/{ticket_id}，返回 AI 服务的原始 payload。"""
    url = f"{settings.AI_SERVICE_BASE_URL.rstrip('/')}/ai/judge/{ticket_id}"
    body = json.dumps({"assume": assume or {}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Internal-Token": settings.AI_SERVICE_TOKEN,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.AI_SERVICE_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise JudgeServiceError(f"AI 服务不可用：{exc}") from exc


def _rule_version(payload: dict) -> str:
    versions = [c.get("version") for c in (payload.get("verdict") or {}).get("citations") or []]
    versions = [v for v in versions if v]
    return max(versions)[:32] if versions else ""


def save_verdict(ticket: Ticket, payload: dict) -> Verdict:
    """把 AI 返回映射为 biz_verdict，并同步工单状态。"""
    verdict = payload.get("verdict") or {}
    refund = payload.get("refund") or {}
    route = payload.get("route") or "manual"
    status_map = {"auto": Ticket.Status.AUTO, "suggest": Ticket.Status.SUGGEST}
    try:
        amount = Decimal(str(refund.get("amount") or "0"))
    except Exception:  # noqa: BLE001 - 脏数据不让整单失败
        amount = Decimal("0")

    obj, _ = Verdict.objects.update_or_create(
        ticket=ticket,
        defaults={
            "status": verdict.get("status") or Verdict.Status.UNKNOWN,
            "liability": verdict.get("liability") or Verdict.Liability.UNKNOWN,
            "refund_amount": amount,
            "currency": refund.get("currency") or "BRL",
            "calc_breakdown": refund.get("breakdown") or {},
            "citations": verdict.get("citations") or [],
            "actions": verdict.get("actions") or [],
            "advice": verdict.get("advice") or [],
            "complaint": payload.get("complaint") or {},
            "reply": payload.get("reply") or "",
            "facts_missing": payload.get("facts_missing") or [],
            "trace": verdict.get("trace") or {},
            "risk": payload.get("risk") or Verdict.Risk.MEDIUM,
            "route": route,
            "rule_version": _rule_version(payload),
        },
    )

    ticket.status = status_map.get(route, Ticket.Status.MANUAL)
    ticket.save(update_fields=["status", "updated_at"])

    # 转人工的判定要落一条复核任务（同工单只保留一个未完成任务）
    from apps.review.services import ensure_review_task

    ensure_review_task(ticket, payload)
    return obj


def judge_ticket(ticket: Ticket, assume: dict | None = None) -> Verdict:
    """判定 + 落库。异常向上抛，交由视图/命令处理。"""
    payload = fetch_judgment(ticket.id, assume=assume)
    return save_verdict(ticket, payload)


def judge_batch(limit: int = 10, only_pending: bool = True) -> dict:
    """批量判定，返回统计。"""
    qs = Ticket.objects.order_by("id")
    if only_pending:
        qs = qs.filter(status=Ticket.Status.PENDING)
    stats = {"total": 0, "ok": 0, "failed": 0, "errors": []}
    for ticket in qs[:limit]:
        stats["total"] += 1
        try:
            judge_ticket(ticket)
            stats["ok"] += 1
        except JudgeServiceError as exc:
            stats["failed"] += 1
            stats["errors"].append(f"{ticket.ticket_no}: {exc}")
    return stats
