"""列表按耐用品筛选：durable / non_durable / unknown。"""
from datetime import datetime, timezone

import pytest
from django.test import Client

from apps.tickets.models import OrderItem, ProductAttr, Ticket


def make_ticket(no, product_id=None):
    t = Ticket.objects.create(
        ticket_no=no,
        tenant_id="t",
        platform="shopee",
        country="BR",
        order_no=no,
        buyer_message="x",
        opened_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    if product_id:
        OrderItem.objects.create(
            ticket=t, order_item_id=1, product_id=product_id,
            price="10.00", freight_value="1.00",
        )
    return t


@pytest.fixture
def dataset(db):
    ProductAttr.objects.create(product_id="p-dur", category="informatica_acessorios", is_durable=True)
    ProductAttr.objects.create(product_id="p-non", category="alimentos", is_durable=False)
    ProductAttr.objects.create(product_id="p-unknown", category="bebes", is_durable=None)
    return {
        "durable": make_ticket("T-DUR", "p-dur"),
        "non_durable": make_ticket("T-NON", "p-non"),
        "unknown": make_ticket("T-UNK", "p-unknown"),
        "no_item": make_ticket("T-NOITEM"),
    }


def _get(params):
    return Client().get("/api/tickets/", params).json()


def test_filter_durable(dataset):
    body = _get({"durability": "durable"})
    assert body["count"] == 1
    assert body["results"][0]["ticket_no"] == "T-DUR"
    assert body["results"][0]["durability"] == "durable"


def test_filter_non_durable(dataset):
    body = _get({"durability": "non_durable"})
    assert body["count"] == 1
    assert body["results"][0]["durability"] == "non_durable"


def test_filter_unknown_includes_null_attr_and_missing_items(dataset):
    body = _get({"durability": "unknown"})
    names = {r["ticket_no"] for r in body["results"]}
    assert names == {"T-UNK", "T-NOITEM"}
    assert all(r["durability"] == "unknown" for r in body["results"])


def test_no_filter_returns_all(dataset):
    assert _get({})["count"] == 4


def test_durability_field_exposed_in_list(dataset):
    body = _get({})
    mapping = {r["ticket_no"]: r["durability"] for r in body["results"]}
    assert mapping == {
        "T-DUR": "durable",
        "T-NON": "non_durable",
        "T-UNK": "unknown",
        "T-NOITEM": "unknown",
    }
