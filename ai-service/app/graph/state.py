"""判定工作流状态：一次判定在节点之间传递的数据。"""
from typing import Any, TypedDict


class JudgeState(TypedDict, total=False):
    # 入参
    ticket_id: int
    assume: dict[str, Any]

    # 数据加载
    ticket: Any            # TicketData
    complaint: dict        # 买家投诉（启发式或 LLM 抽取）
    facts: dict            # Facts 字典
    rule_ids: list[str]    # 检索命中的规则 ID
    candidates: list       # RuleSpec 列表（含 condition）

    # 结果
    verdict: Any           # Verdict
    refund: dict           # 金额结果
    reply: str             # 买家话术
    route: str             # auto / suggest / manual
    risk: str              # low / medium / high
    errors: list[str]
    trace: Any             # observability.Trace（可选）
