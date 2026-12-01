"""规则求值 → 冲突消解 → 三态结论与引用。

排序：priority 小的先；exempt 先于其它；带类目的具体规则先于通用规则。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from app.engine.dsl import could_apply, evaluate_with_trace

LIABILITY_BY_EFFECT = {
    "seller_liable": "seller",
    "buyer_liable": "buyer",
    "carrier_liable": "carrier",
    "exempt": "platform",
}


@dataclass
class RuleSpec:
    rule_id: str
    version: str = "v1"
    title: str = ""
    effect: str = "exempt"
    condition: dict = field(default_factory=dict)
    priority: int = 100
    action: str = ""
    category: str = ""
    source_url: str = ""
    kind: str = "judge"  # judge | procedure（只给动作建议）| metric（指标说明）
    grants_refund: bool = True   # 只有它命中了，才允许判「符合退款」
    critical: bool = False       # unknown 且可能适用时，整体降级为「信息不足」
    blocks_refund: bool = False  # 命中即判「不符合退款」，责任按 effect 归属


@dataclass
class Verdict:
    status: str  # eligible | ineligible | unknown
    liability: str  # seller | buyer | carrier | platform | unknown
    matched: list[dict]
    unknowns: list[dict]
    actions: list[str]
    citations: list[dict]
    trace: dict[str, list[str]]
    advice: list[str] = field(default_factory=list)
    refund_basis: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "liability": self.liability,
            "matched": [m["rule_id"] for m in self.matched],
            "unknowns": [u["rule_id"] for u in self.unknowns],
            "actions": self.actions,
            "advice": self.advice,
            "refund_basis": self.refund_basis,
            "citations": self.citations,
            "trace": self.trace,
        }


def _sort_key(item: tuple[RuleSpec, bool | None, list[str]]):
    rule, _, _ = item
    return (
        rule.priority,
        0 if rule.effect == "exempt" else 1,
        0 if rule.category else 1,
        rule.rule_id,
    )


def judge(facts: dict[str, Any], rules: Iterable[RuleSpec]) -> Verdict:
    evaluated: list[tuple[RuleSpec, bool | None, list[str]]] = []
    advice: list[str] = []
    for rule in rules:
        if rule.kind == "metric":
            continue  # 指标类规则只做说明，不参与逐单判定
        if not rule.condition:
            continue
        result, trace = evaluate_with_trace(rule.condition, facts)
        if rule.kind == "procedure":
            # 过程性条款：命中只给动作建议，不影响责任归属与状态
            if result is True and rule.action and rule.action not in advice:
                advice.append(rule.action)
            continue
        evaluated.append((rule, result, trace))

    matched = sorted([x for x in evaluated if x[1] is True], key=_sort_key)
    # 只保留"有可能成立"的未知规则：其余条件已明确不成立的，不列进待补信息
    unknowns = sorted(
        [x for x in evaluated if x[1] is None and could_apply(x[0].condition, facts)],
        key=_sort_key,
    )

    exempt_matches = [x for x in matched if x[0].effect == "exempt"]
    blocking_matches = [x for x in matched if x[0].blocks_refund]
    refund_matches = [x for x in matched if x[0].grants_refund and x[0].effect != "exempt"]
    critical_unknown = [x for x in unknowns if x[0].critical]

    if blocking_matches:
        # 阻断规则优先：超期、多次未寄回等，命中即不符合，责任按规则归属
        top = blocking_matches[0][0]
        status, liability = "ineligible", LIABILITY_BY_EFFECT.get(top.effect, "unknown")
    elif exempt_matches:
        # 例外条款优先：命中就算不符合
        status, liability = "ineligible", "platform"
    elif critical_unknown:
        # 关键资格规则缺信息（如"是不是耐用品"），不能被通用条款单独放行
        status, liability = "unknown", "unknown"
    elif refund_matches:
        top = refund_matches[0][0]
        status, liability = "eligible", LIABILITY_BY_EFFECT.get(top.effect, "unknown")
    elif matched:
        # 命中的规则都不构成退款依据（例如只有"发货超时"）→ 不判符合，也不自动拒绝
        status, liability = "unknown", "unknown"
    elif unknowns:
        # 只有"未知"、没有"成立"：信息不足，转人工
        status, liability = "unknown", "unknown"
    else:
        status, liability = "ineligible", "unknown"

    actions: list[str] = []
    for rule, _, _ in matched:
        action = rule.action or rule.effect
        if action not in actions:
            actions.append(action)

    citations = [
        {
            "rule_id": r.rule_id,
            "version": r.version,
            "title": r.title,
            "effect": r.effect,
            "source_url": r.source_url,
        }
        for r, _, _ in matched
    ]
    trace = {r.rule_id: tr for r, _, tr in matched + unknowns}
    refund_basis = [r.rule_id for r, _, _ in refund_matches]

    return Verdict(
        status=status,
        liability=liability,
        matched=[
            {"rule_id": r.rule_id, "version": r.version, "effect": r.effect, "priority": r.priority}
            for r, _, _ in matched
        ],
        unknowns=[
            {"rule_id": r.rule_id, "version": r.version, "effect": r.effect} for r, _, _ in unknowns
        ],
        actions=actions,
        citations=citations,
        trace=trace,
        advice=advice,
        refund_basis=refund_basis,
    )
