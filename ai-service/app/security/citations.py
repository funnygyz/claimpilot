"""校验引用：规则存在、有 http 来源、符合退款时必须有退款依据。"""
from __future__ import annotations

from typing import Any, Iterable


def validate_citations(verdict: Any, candidates: Iterable[Any]) -> list[str]:
    if verdict is None:
        return []
    by_id = {r.rule_id: r for r in candidates}
    issues: list[str] = []

    for citation in verdict.citations:
        rid = citation.get("rule_id")
        rule = by_id.get(rid)
        if rule is None:
            issues.append(f"引用 {rid} 不在候选规则中")
            continue
        if not str(getattr(rule, "source_url", "") or "").startswith("http"):
            issues.append(f"引用 {rid} 缺少可访问的来源链接")

    if verdict.status == "eligible":
        if not verdict.refund_basis:
            issues.append("结论为符合退款，但没有退款依据条款")
        if not verdict.citations:
            issues.append("结论为符合退款，但没有任何条款引用")

    return issues
