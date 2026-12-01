"""判定落库的测试：字段映射、幂等、接口 200/503（AI 调用被 mock）。"""
from decimal import Decimal

import pytest
from django.test import Client
from django.utils import timezone

from apps.tickets.models import Ticket, Verdict
from apps.tickets.services import judge as judge_service

PAYLOAD = {
    "ticket_id": 1,
    "ticket_no": "OL-T1",
    "complaint": {"type": "damaged", "demand": "refund_full", "method": "llm", "confidence": 0.9},
    "facts_missing": ["buyer.return_attempts"],
    "rule_ids": ["SHOPEE-BR-RF-5a"],
    "verdict": {
        "status": "eligible",
        "liability": "seller",
        "matched": [{"rule_id": "SHOPEE-BR-RF-5a", "version": "2024-06-18", "effect": "seller_liable", "priority": 30}],
        "unknowns": [],
        "actions": ["seller_bears_return_freight", "refund"],
        "advice": ["request_evidence"],
        "citations": [{"rule_id": "SHOPEE-BR-RF-5a", "version": "2024-06-18", "title": "运费责任", "effect": "seller_liable", "source_url": "https://example.com"}],
        "trace": {"SHOPEE-BR-RF-5a": ["all → True"]},
    },
    "refund": {"amount": "18.12", "currency": "BRL", "cash_paid": "18.12", "breakdown": {"mode": "full"}},
    "reply": "Olá! Reembolso de 18,12 BRL.",
    "route": "auto",
    "risk": "low",
    "errors": [],
}


@pytest.fixture
def ticket(db):
    return Ticket.objects.create(
        ticket_no="OL-T1",
        tenant_id="tenant-1",
        platform="shopee",
        country="BR",
        order_no="ORDER-1",
        buyer_message="Recebi o produto quebrado",
        opened_at=timezone.now(),
    )


def test_save_verdict_maps_fields(ticket):
    verdict = judge_service.save_verdict(ticket, PAYLOAD)
    assert verdict.status == "eligible"
    assert verdict.liability == "seller"
    assert verdict.refund_amount == Decimal("18.12")
    assert verdict.currency == "BRL"
    assert verdict.route == "auto"
    assert verdict.rule_version == "2024-06-18"
    assert verdict.actions == ["seller_bears_return_freight", "refund"]
    assert verdict.complaint["type"] == "damaged"
    assert verdict.reply.startswith("Olá")
    assert verdict.facts_missing == ["buyer.return_attempts"]
    assert verdict.trace["SHOPEE-BR-RF-5a"] == ["all → True"]


def test_save_verdict_updates_ticket_status(ticket):
    judge_service.save_verdict(ticket, PAYLOAD)
    ticket.refresh_from_db()
    assert ticket.status == Ticket.Status.AUTO


def test_save_verdict_is_idempotent(ticket):
    judge_service.save_verdict(ticket, PAYLOAD)
    judge_service.save_verdict(ticket, PAYLOAD)
    assert Verdict.objects.filter(ticket=ticket).count() == 1


def test_judge_ticket_uses_service(ticket, monkeypatch):
    monkeypatch.setattr(judge_service, "fetch_judgment", lambda tid, assume=None: PAYLOAD)
    verdict = judge_service.judge_ticket(ticket)
    assert verdict.refund_amount == Decimal("18.12")


def test_api_judge_returns_verdict(ticket, monkeypatch):
    monkeypatch.setattr(judge_service, "fetch_judgment", lambda tid, assume=None: PAYLOAD)
    resp = Client().post(f"/api/tickets/{ticket.id}/judge/", data="{}", content_type="application/json")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "eligible"
    assert body["refund_amount"] == "18.12"


def test_api_judge_503_when_ai_down(ticket, monkeypatch):
    def boom(tid, assume=None):
        raise judge_service.JudgeServiceError("AI 服务不可用")

    monkeypatch.setattr(judge_service, "fetch_judgment", boom)
    resp = Client().post(f"/api/tickets/{ticket.id}/judge/", data="{}", content_type="application/json")
    assert resp.status_code == 503
    ticket.refresh_from_db()
    assert ticket.status == Ticket.Status.PENDING  # 失败后状态回滚
    assert not Verdict.objects.filter(ticket=ticket).exists()
