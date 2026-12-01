"""冒烟测试：服务能起来、探针能通、工单接口能返回空列表。"""
import pytest
from django.test import Client


@pytest.fixture
def client():
    return Client()


def test_health(client):
    resp = client.get("/api/health/")
    assert resp.status_code == 200
    assert resp.json()["service"] == "claimpilot-backend"


def test_ticket_list_empty(client, db):
    """`db` fixture 才会开启数据库访问（pytest-django 的硬性要求）。"""
    resp = client.get("/api/tickets/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 0
    assert body["results"] == []


def test_schema(client):
    resp = client.get("/api/schema/")
    assert resp.status_code == 200
