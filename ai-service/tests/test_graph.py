"""编排的单测：用假 repo / 假检索跑通 8 个节点（不依赖 PG 与 Milvus）。"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.config import Settings
from app.engine.refund import Item, Payment
from app.engine.verdict import RuleSpec
from app.graph.build import GraphContext, build_graph, summarize
from app.repo import TicketData

T0 = datetime(2025, 3, 1, 8, 0, tzinfo=timezone.utc)


def make_ticket(price="100.00", freight="0.00", days_after=60, is_durable=None):
    delivered = T0 + timedelta(hours=72)
    return TicketData(
        id=1,
        ticket_no="OL-TEST-0001",
        platform="shopee",
        country="BR",
        opened_at=delivered + timedelta(days=days_after),
        buyer_message="Recebi o produto quebrado, quero reembolso total!",
        buyer_lang="pt",
        events=[
            {"event_type": "paid", "occurred_at": T0},
            {"event_type": "shipped", "occurred_at": T0 + timedelta(hours=24)},
            {"event_type": "delivered", "occurred_at": delivered},
            {"event_type": "dispute_opened", "occurred_at": delivered + timedelta(days=days_after)},
        ],
        items=[Item(1, Decimal(price), Decimal(freight))],
        payments=[Payment("credit_card", Decimal(price) + Decimal(freight))],
        seller_id="seller-1",
        is_durable=is_durable,
        category="informatica_acessorios" if is_durable is not None else None,
    )


class FakeRepo:
    def __init__(self, ticket, rules):
        self.ticket = ticket
        self.rules = rules

    def load_ticket(self, tid):
        return self.ticket

    def load_rules(self, rule_ids=None):
        if not rule_ids:
            return self.rules
        return [r for r in self.rules if r.rule_id in rule_ids]


class FakeRetriever:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, **kwargs):
        return [{"rule_id": i} for i in self.ids]


def damaged_rule():
    return RuleSpec(
        rule_id="RF-2a", version="t", title="可退货情形", effect="seller_liable",
        priority=80,
        condition={"any": [{"field": "complaint.type", "op": "==", "value": "damaged"}]},
    )


def window_rule():
    return RuleSpec(
        rule_id="RF-1.2a", version="t", title="质量退款时限", effect="seller_liable",
        priority=60,
        condition={"all": [
            {"field": "order.is_durable", "op": "==", "value": True},
            {"field": "timeline.days_since_delivered", "op": "<=", "value": 90},
        ]},
    )


def run(ticket, rules, ids, assume, categories=None):
    ctx = GraphContext(
        repo=FakeRepo(ticket, rules),
        retriever=FakeRetriever(ids),
        settings=Settings(),
        rules=rules,
        categories=categories,
    )
    graph = build_graph(ctx)
    state = graph.invoke({"ticket_id": 1, "assume": assume})
    return summarize(state)


def test_eligible_full_flow():
    out = run(make_ticket(), [damaged_rule(), window_rule()], ["RF-2a", "RF-1.2a"],
              {"type": "damaged", "is_durable": True, "seller_fault": True})
    assert out["verdict"]["status"] == "eligible"
    assert out["verdict"]["liability"] == "seller"
    assert out["refund"]["amount"] == "100.00"
    assert out["route"] == "suggest"          # 100 在 50~500 之间
    assert "OL-TEST-0001" in out["reply"]
    assert out["errors"] == []


@pytest.mark.parametrize(
    ("price", "route", "risk"),
    [("10.00", "auto", "low"), ("100.00", "suggest", "medium"), ("1000.00", "manual", "high")],
)
def test_route_by_amount(price, route, risk):
    out = run(make_ticket(price=price), [damaged_rule()], ["RF-2a"],
              {"type": "damaged", "seller_fault": True})
    assert (out["route"], out["risk"]) == (route, risk)


def test_unknown_when_facts_missing():
    out = run(make_ticket(), [window_rule()], ["RF-1.2a"], {"type": "damaged"})
    assert out["verdict"]["status"] == "unknown"
    assert out["route"] == "manual"
    assert out["risk"] == "high"
    assert out["refund"]["amount"] == "0.00"  # 信息不足不给金额
    assert "timeline.days_since_delivered" not in out["facts_missing"]


def test_ineligible_returns_zero_refund():
    exempt = RuleSpec(
        rule_id="RF-1.2b", version="t", title="数字商品例外", effect="exempt", priority=20,
        condition={"all": [{"field": "order.is_digital", "op": "==", "value": True}]},
    )
    out = run(make_ticket(), [exempt], ["RF-1.2b"], {"type": "damaged", "is_digital": True})
    assert out["verdict"]["status"] == "ineligible"
    assert out["verdict"]["liability"] == "platform"
    assert out["refund"]["amount"] == "0.00"


def test_missing_ticket_reports_error():
    class EmptyRepo:
        def load_ticket(self, tid):
            return None

        def load_rules(self, rule_ids=None):
            return []

    ctx = GraphContext(repo=EmptyRepo(), retriever=FakeRetriever([]), settings=Settings(), rules=[])
    state = build_graph(ctx).invoke({"ticket_id": 999, "assume": {}})
    out = summarize(state)
    assert "ticket not found" in out["errors"]
    assert out["route"] == "manual"


def test_citations_and_actions_present():
    out = run(make_ticket(), [damaged_rule(), window_rule()], ["RF-2a", "RF-1.2a"],
              {"type": "damaged", "is_durable": True, "seller_fault": True})
    assert out["verdict"]["matched"]
    assert out["verdict"]["citations"]
    # 人工给定 type 时标注为 manual_assumption；纯启发式为 heuristic
    assert out["complaint"]["method"] == "manual_assumption"


def test_window_rule_uses_product_attribute():
    """不传 assume 时，耐用品标记来自商品属性（biz_product_attr）。"""
    out = run(make_ticket(is_durable=True), [window_rule()], ["RF-1.2a"], {})
    assert out["verdict"]["status"] == "eligible"
    assert out["verdict"]["matched"] == ["RF-1.2a"]


def test_window_rule_unknown_without_product_attribute():
    out = run(make_ticket(), [window_rule()], ["RF-1.2a"], {})
    assert out["verdict"]["status"] == "unknown"
    assert out["route"] == "manual"


class FakeCategories:
    """模拟 Neo4j：内衣类目不支持无理由退货。"""

    def blocked_types(self, category_id):
        return ("changed_mind",) if category_id == "fashion_underwear_e_moda_praia" else ()


def changed_mind_rule():
    return RuleSpec(
        rule_id="RF-2a", version="t", title="可退情形", effect="seller_liable",
        priority=80,
        condition={"any": [{"all": [
            {"field": "complaint.type", "op": "==", "value": "changed_mind"},
            {"field": "category.blocked_types", "op": "not_contains", "value": "changed_mind"},
        ]}]},
    )


def category_blocker_rule():
    return RuleSpec(
        rule_id="SHOPEE-BR-CAT-NO-REASON", version="t", title="类目例外",
        effect="exempt", priority=18,
        condition={"all": [
            {"field": "complaint.type", "op": "==", "value": "changed_mind"},
            {"field": "category.blocked_types", "op": "contains", "value": "changed_mind"},
        ]},
        grants_refund=False, blocks_refund=True,
    )


def test_blocked_category_blocks_changed_mind():
    ticket = make_ticket()
    ticket.category = "fashion_underwear_e_moda_praia"
    ticket.buyer_message = "尺寸不合适，我不想要了"
    rules = [changed_mind_rule(), category_blocker_rule()]
    out = run(ticket, rules, ["RF-2a"], {}, categories=FakeCategories())
    assert out["verdict"]["status"] == "ineligible"
    assert "SHOPEE-BR-CAT-NO-REASON" in out["verdict"]["matched"]


def test_category_without_exception_still_eligible():
    ticket = make_ticket()
    ticket.category = "informatica_acessorios"
    ticket.buyer_message = "尺寸不合适，我不想要了"
    rules = [changed_mind_rule(), category_blocker_rule()]
    out = run(ticket, rules, ["RF-2a"], {}, categories=FakeCategories())
    assert out["verdict"]["status"] == "eligible"
