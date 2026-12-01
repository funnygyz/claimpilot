"""判定链路的纯函数单测：Facts / DSL / Verdict（不依赖数据库与网络）。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.engine.dsl import DslError, evaluate, evaluate_with_trace
from app.engine.facts import build_facts, missing_keys
from app.engine.verdict import RuleSpec, judge

T0 = datetime(2025, 3, 1, 8, 0, tzinfo=timezone.utc)


def h(n: float) -> datetime:
    return T0 + timedelta(hours=n)
def test_facts_compute_durations_and_window():
    f = build_facts(
        ticket={"platform": "shopee", "country": "BR", "opened_at": h(24 * 60)},
        timeline_events=[
            {"event_type": "paid", "occurred_at": h(0)},
            {"event_type": "shipped", "occurred_at": h(24)},
            {"event_type": "delivered", "occurred_at": h(72)},
            {"event_type": "dispute_opened", "occurred_at": h(24 * 60)},
        ],
        order={"goods_total": "100.00", "freight_total": "10.00", "paid_total": "110.00"},
    )
    assert f["timeline.hours_paid_to_ship"] == 24.0
    assert f["timeline.days_since_delivered"] == pytest.approx(57.0)
    assert f["timeline.is_delivered"] is True
    assert f["order.cash_paid"] == "110.00"


def test_facts_missing_events_are_none_not_zero():
    f = build_facts(ticket={}, timeline_events=[{"event_type": "paid", "occurred_at": h(0)}])
    assert f["timeline.shipped_at"] is None
    assert f["timeline.days_since_delivered"] is None
    assert "timeline.days_since_delivered" in missing_keys(f)


def test_facts_complaint_unknown_stays_none():
    f = build_facts(ticket={}, timeline_events=[], complaint={})
    assert f["complaint.type"] is None
    assert f["order.is_durable"] is None
def test_dsl_leaf_comparisons():
    facts = {"a": 10, "b": "x"}
    assert evaluate({"field": "a", "op": ">=", "value": 10}, facts) is True
    assert evaluate({"field": "a", "op": "<", "value": 10}, facts) is False
    assert evaluate({"field": "b", "op": "in", "value": ["x", "y"]}, facts) is True


def test_dsl_missing_field_is_unknown():
    assert evaluate({"field": "nope", "op": "==", "value": 1}, {}) is None


def test_dsl_exists_ops():
    assert evaluate({"field": "a", "op": "exists"}, {"a": 1}) is True
    assert evaluate({"field": "a", "op": "exists"}, {}) is False
    assert evaluate({"field": "a", "op": "not_exists"}, {}) is True


def test_dsl_contains_ops():
    facts = {"category.blocked_types": ["changed_mind"]}
    assert evaluate({"field": "category.blocked_types", "op": "contains", "value": "changed_mind"}, facts) is True
    assert evaluate({"field": "category.blocked_types", "op": "not_contains", "value": "changed_mind"}, facts) is False
    assert evaluate({"field": "category.blocked_types", "op": "contains", "value": "damaged"}, facts) is False


def test_dsl_all_false_short_circuits_unknown():
    node = {"all": [{"field": "a", "op": "==", "value": 1}, {"field": "b", "op": "==", "value": 1}]}
    # a 为 False 时，即使 b 未知也应为 False
    assert evaluate(node, {"a": 2}) is False


def test_dsl_any_true_wins_over_unknown():
    node = {"any": [{"field": "a", "op": "==", "value": 1}, {"field": "b", "op": "==", "value": 1}]}
    assert evaluate(node, {"a": 1}) is True


def test_dsl_not_unknown_propagates():
    assert evaluate({"not": {"field": "a", "op": "==", "value": 1}}, {}) is None


def test_dsl_type_mismatch_is_unknown_not_crash():
    assert evaluate({"field": "a", "op": ">", "value": 1}, {"a": "字符串"}) is None


def test_dsl_invalid_node_raises():
    with pytest.raises(DslError):
        evaluate({"foo": 1}, {})


def test_dsl_trace_is_readable():
    result, trace = evaluate_with_trace(
        {"all": [{"field": "a", "op": "==", "value": 1}, {"field": "b", "op": "<", "value": 5}]},
        {"a": 1, "b": 3},
    )
    assert result is True
    assert any("a == 1" in line for line in trace)
    assert trace[-1].endswith("all → True")
def rule(rule_id, effect="seller_liable", priority=100, condition=None, action="", kind="judge",
         grants_refund=True, critical=False, blocks_refund=False):
    return RuleSpec(
        rule_id=rule_id,
        version="t",
        title=rule_id,
        effect=effect,
        priority=priority,
        condition=condition or {"always": True},
        action=action,
        kind=kind,
        grants_refund=grants_refund,
        critical=critical,
        blocks_refund=blocks_refund,
    )


def test_verdict_match_seller():
    v = judge({"a": 1}, [rule("R1", condition={"field": "a", "op": "==", "value": 1})])
    assert v.status == "eligible"
    assert v.liability == "seller"
    assert v.matched[0]["rule_id"] == "R1"
    assert v.citations[0]["rule_id"] == "R1"


def test_verdict_unknown_when_only_unknown_rules():
    v = judge({}, [rule("R1", condition={"field": "missing", "op": "==", "value": 1})])
    assert v.status == "unknown"
    assert v.liability == "unknown"
    assert v.unknowns[0]["rule_id"] == "R1"


def test_verdict_ineligible_when_all_false():
    v = judge({"a": 2}, [rule("R1", condition={"field": "a", "op": "==", "value": 1})])
    assert v.status == "ineligible"
    assert v.matched == []


def test_verdict_exempt_wins_by_priority():
    rules = [
        rule("SELLER", effect="seller_liable", priority=100),
        rule("EXEMPT", effect="exempt", priority=10),
    ]
    v = judge({}, rules)
    assert v.matched[0]["rule_id"] == "EXEMPT"
    assert v.status == "ineligible"
    assert v.liability == "platform"


def test_verdict_exempt_wins_even_with_same_priority():
    rules = [
        rule("SELLER", effect="seller_liable", priority=50),
        rule("EXEMPT", effect="exempt", priority=50),
    ]
    assert judge({}, rules).matched[0]["rule_id"] == "EXEMPT"


def test_verdict_metric_rules_are_skipped():
    rules = [
        rule("METRIC", condition={"always": True}, kind="metric"),
        rule("REAL", condition={"field": "a", "op": "==", "value": 1}),
    ]
    v = judge({"a": 1}, rules)
    assert [m["rule_id"] for m in v.matched] == ["REAL"]


def test_verdict_actions_are_unique():
    rules = [rule("A", action="refund", priority=10), rule("B", action="refund", priority=20)]
    v = judge({}, rules)
    assert v.actions == ["refund"]


def test_verdict_trace_covers_matched_and_unknown():
    rules = [
        rule("HIT", condition={"field": "a", "op": "==", "value": 1}),
        rule("UNK", condition={"field": "missing", "op": "==", "value": 1}),
    ]
    v = judge({"a": 1}, rules)
    assert set(v.trace) == {"HIT", "UNK"}


def test_verdict_to_dict_is_json_safe():
    v = judge({"a": 1}, [rule("R1", condition={"field": "a", "op": "==", "value": 1})])
    d = v.to_dict()
    assert d["status"] == "eligible"
    assert d["matched"] == ["R1"]
def test_non_refund_rule_alone_is_not_eligible():
    """只命中"发货超时"这类提醒规则，不能判符合退款。"""
    late = rule("SHIP-4", grants_refund=False, action="late_ship_warning")
    v = judge({}, [late])
    assert v.status == "unknown"
    assert [m["rule_id"] for m in v.matched] == ["SHIP-4"]
    assert v.actions == ["late_ship_warning"]
    assert v.refund_basis == []


def test_refund_basis_lists_only_grants_refund():
    basis = rule("RF-2a", priority=80)
    late = rule("SHIP-4", grants_refund=False, priority=55)
    v = judge({}, [basis, late])
    assert v.status == "eligible"
    assert v.refund_basis == ["RF-2a"]
    assert {m["rule_id"] for m in v.matched} == {"RF-2a", "SHIP-4"}


def test_critical_unknown_blocks_eligible():
    """通用条款成立、但关键资格规则缺信息 → 不能直接判符合。"""
    basis = rule("RF-2a", priority=80)
    window = rule(
        "RF-1.2a", priority=60, critical=True,
        condition={"field": "order.is_durable", "op": "==", "value": True},
    )
    v = judge({}, [basis, window])
    assert v.status == "unknown"
    assert v.liability == "unknown"
    assert any(u["rule_id"] == "RF-1.2a" for u in v.unknowns)


def test_critical_rule_known_false_does_not_block():
    basis = rule("RF-2a", priority=80)
    window = rule(
        "RF-1.2a", priority=60, critical=True,
        condition={"field": "order.is_durable", "op": "==", "value": True},
    )
    v = judge({"order.is_durable": False}, [basis, window])
    assert v.status == "eligible"  # 关键规则明确不成立，走通用条款


def test_exempt_beats_critical_unknown():
    exempt = rule("RF-1.2b", effect="exempt", priority=20)
    window = rule(
        "RF-1.2a", priority=60, critical=True,
        condition={"field": "order.is_durable", "op": "==", "value": True},
    )
    v = judge({}, [exempt, window])
    assert v.status == "ineligible"


def test_blocking_rule_forces_ineligible_with_liability():
    basis = rule("RF-2a", priority=80)
    blocker = rule("RF-2d", effect="buyer_liable", priority=40, blocks_refund=True, grants_refund=False)
    v = judge({}, [basis, blocker])
    assert v.status == "ineligible"
    assert v.liability == "buyer"


def test_blocking_beats_critical_unknown():
    blocker = rule("EXP", effect="exempt", priority=10, blocks_refund=True, grants_refund=False)
    window = rule(
        "W", priority=60, critical=True,
        condition={"field": "order.is_durable", "op": "==", "value": True},
    )
    v = judge({}, [blocker, window])
    assert v.status == "ineligible"
