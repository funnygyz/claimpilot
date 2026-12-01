"""CSRF 链路测试：cookie 下发、可信来源放行、非可信来源拒绝。"""
from datetime import datetime, timezone

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.tickets.models import Ticket
from apps.tickets.services import judge as judge_service

PAYLOAD = {
    "verdict": {
        "status": "eligible",
        "liability": "seller",
        "citations": [{"rule_id": "SHOPEE-BR-RF-5a", "version": "2024-06-18"}],
        "actions": [],
        "advice": [],
        "trace": {},
    },
    "refund": {"amount": "1.00", "currency": "BRL", "breakdown": {}},
    "reply": "ok",
    "route": "auto",
    "risk": "low",
    "complaint": {"type": "damaged"},
    "facts_missing": [],
    "errors": [],
}


@pytest.fixture
def ticket(db):
    return Ticket.objects.create(
        ticket_no="OL-CSRF-1",
        tenant_id="t",
        platform="shopee",
        country="BR",
        order_no="O-1",
        buyer_message="quebrado",
        opened_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def admin_user(db):
    return get_user_model().objects.create_user(username="csrf-admin", password="x")


def test_csrf_endpoint_sets_cookie(db):
    resp = Client().get("/api/csrf/")
    assert resp.status_code == 200
    assert "csrftoken" in resp.cookies


def test_judge_allows_trusted_origin(ticket, admin_user, monkeypatch):
    monkeypatch.setattr(judge_service, "fetch_judgment", lambda tid, assume=None: PAYLOAD)
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    client.get("/api/csrf/")
    token = client.cookies["csrftoken"].value

    resp = client.post(
        f"/api/tickets/{ticket.id}/judge/",
        data="{}",
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
        HTTP_ORIGIN="http://127.0.0.1:5173",
    )
    assert resp.status_code == 200


def test_judge_rejects_untrusted_origin(ticket, admin_user, monkeypatch):
    monkeypatch.setattr(judge_service, "fetch_judgment", lambda tid, assume=None: PAYLOAD)
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    client.get("/api/csrf/")
    token = client.cookies["csrftoken"].value

    resp = client.post(
        f"/api/tickets/{ticket.id}/judge/",
        data="{}",
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
        HTTP_ORIGIN="http://evil.example",
    )
    assert resp.status_code == 403
