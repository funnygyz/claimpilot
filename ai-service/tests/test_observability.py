"""可观测性测试：trace 落盘、节点耗时、事件记录、关闭开关。"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.engine.refund import Item, Payment
from app.engine.verdict import RuleSpec
from app.graph.build import GraphContext, build_graph, summarize
from app.observability import Trace
from app.repo import TicketData

T0 = datetime(2025, 3, 1, tzinfo=timezone.utc)


class FakeRepo:
    def __init__(self, ticket, rules):
        self.ticket, self.rules = ticket, rules

    def load_ticket(self, tid):
        return self.ticket

    def load_rules(self, rule_ids=None):
        return self.rules


class FakeRetriever:
    def search(self, query, **kwargs):
        return [{"rule_id": "RF-2a"}]


def make_ticket():
    delivered = T0 + timedelta(hours=72)
    return TicketData(
        id=1, ticket_no="OL-TRACE-1", platform="shopee", country="BR",
        opened_at=delivered + timedelta(days=10), buyer_message="quebrado",
        buyer_lang="pt",
        events=[
            {"event_type": "paid", "occurred_at": T0},
            {"event_type": "shipped", "occurred_at": T0 + timedelta(hours=24)},
            {"event_type": "delivered", "occurred_at": delivered},
            {"event_type": "dispute_opened", "occurred_at": delivered + timedelta(days=10)},
        ],
        items=[Item(1, Decimal("100"), Decimal("0"))],
        payments=[Payment("credit_card", Decimal("100"))],
        is_durable=True,
    )


def rules():
    return [
        RuleSpec(
            rule_id="RF-2a", version="t", title="可退情形", effect="seller_liable",
            priority=80,
            condition={"any": [{"field": "complaint.type", "op": "==", "value": "damaged"}]},
        ),
        RuleSpec(
            rule_id="RF-1.2a", version="t", title="窗口", effect="seller_liable",
            priority=60, critical=True,
            condition={
                "all": [
                    {"field": "complaint.type", "op": "in", "value": ["damaged"]},
                    {"field": "order.is_durable", "op": "==", "value": True},
                    {"field": "timeline.days_since_delivered", "op": "<=", "value": 90},
                ]
            },
        ),
    ]


def test_trace_writes_jsonl(tmp_path):
    trace = Trace(ticket_id=1, path=str(tmp_path / "t.jsonl"))
    with trace.span("judge"):
        pass
    trace.event("complaint", type="damaged")
    record = trace.finish(status="eligible")

    lines = (tmp_path / "t.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert record["spans"]["judge"] >= 0
    assert record["events"][0]["type"] == "damaged"
    assert record["status"] == "eligible"


def test_trace_disabled_writes_nothing(tmp_path):
    trace = Trace(ticket_id=1, path=str(tmp_path / "off.jsonl"), enabled=False)
    trace.finish()
    assert not (tmp_path / "off.jsonl").exists()


def test_graph_records_node_spans(tmp_path):
    ctx = GraphContext(repo=FakeRepo(make_ticket(), rules()), retriever=FakeRetriever(), settings=None, rules=rules())
    # settings 仅分流会用到，这里用最小替身
    class S:
        auto_refund_limit = 50
        manual_refund_limit = 500

    ctx.settings = S()
    trace = Trace(ticket_id=1, path=str(tmp_path / "g.jsonl"))
    state = build_graph(ctx).invoke({"ticket_id": 1, "assume": {"type": "damaged"}, "trace": trace})
    out = summarize(state)
    record = trace.finish(status=(out.get("verdict") or {}).get("status"), route=out.get("route"))

    assert "judge" in record["spans"]
    assert "retrieve_rules" in record["spans"]
    assert (tmp_path / "g.jsonl").exists()
