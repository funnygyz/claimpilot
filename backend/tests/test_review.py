"""审批流测试：任务生成、领取、结论、状态机与列表过滤。"""
from datetime import datetime, timezone

import pytest
from django.test import Client

from apps.review.models import ReviewTask
from apps.tickets.models import Ticket, Verdict
from apps.tickets.services import judge as judge_service

AUTO_PAYLOAD = {
    "verdict": {"status": "eligible", "liability": "seller", "citations": [], "actions": [],
                "advice": [], "trace": {}},
    "refund": {"amount": "18.12", "currency": "BRL", "breakdown": {}},
    "reply": "ok", "route": "auto", "risk": "low",
    "complaint": {"type": "damaged"}, "facts_missing": [], "errors": [],
}

MANUAL_PAYLOAD = {
    **AUTO_PAYLOAD,
    "route": "manual",
    "risk": "high",
    "verdict": {"status": "unknown", "liability": "unknown", "citations": [], "actions": [],
                "advice": [], "trace": {}},
    "refund": {"amount": "0.00", "currency": "BRL", "breakdown": {}},
    "complaint": {"type": "other", "injection_suspected": True},
}


@pytest.fixture
def ticket(db):
    return Ticket.objects.create(
        ticket_no="OL-REV-1", tenant_id="t", platform="shopee", country="BR",
        order_no="O-1", buyer_message="x",
        opened_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


def _decide(client, task_id, decision, note=""):
    return client.post(
        f"/api/reviews/{task_id}/decide/",
        data=f'{{"decision": "{decision}", "note": "{note}"}}',
        content_type="application/json",
    )


def test_manual_verdict_creates_review_task(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    task = ReviewTask.objects.get(ticket=ticket)
    assert task.status == ReviewTask.Status.PENDING
    assert task.reason == ReviewTask.Reason.INJECTION_SUSPECTED


def test_auto_verdict_does_not_create_task(ticket):
    judge_service.save_verdict(ticket, AUTO_PAYLOAD)
    assert ReviewTask.objects.filter(ticket=ticket).count() == 0


def test_repeated_judgement_reuses_open_task(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    assert ReviewTask.objects.filter(ticket=ticket).count() == 1


def test_claim_then_decide(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    task = ReviewTask.objects.get(ticket=ticket)
    client = Client()

    claimed = client.post(f"/api/reviews/{task.id}/claim/")
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "in_progress"

    decided = _decide(client, task.id, "approved", "证据齐全")
    assert decided.status_code == 200
    body = decided.json()
    assert body["status"] == "done"
    assert body["decision"] == "approved"
    assert body["decided_at"] is not None

    task.refresh_from_db()
    assert task.note == "证据齐全"


def test_cannot_decide_twice(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    task = ReviewTask.objects.get(ticket=ticket)
    client = Client()
    assert _decide(client, task.id, "approved").status_code == 200
    assert _decide(client, task.id, "rejected").status_code == 400


def test_invalid_decision_rejected(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    task = ReviewTask.objects.get(ticket=ticket)
    assert _decide(Client(), task.id, "maybe").status_code == 400


def test_list_filters_by_status(ticket):
    judge_service.save_verdict(ticket, MANUAL_PAYLOAD)
    body = Client().get("/api/reviews/", {"status": "pending"}).json()
    assert body["count"] == 1
    assert body["results"][0]["ticket_no"] == "OL-REV-1"
    assert body["results"][0]["reason_label"] == "疑似注入"
