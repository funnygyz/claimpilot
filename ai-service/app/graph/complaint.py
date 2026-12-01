"""投诉抽取的启发式兜底：多语言关键词 + 评分。

LLM 抽取失败或返回非法值时使用，返回结构与 LLM 版本一致。
"""
from __future__ import annotations

import re
from typing import Any

# 多语言关键词（葡/西/英/中），按"最具体优先"匹配
_PATTERNS: list[tuple[str, list[str]]] = [
    ("damaged", ["quebrad", "danificad", "broken", "damaged", "破损", "坏了", "摔坏"]),
    ("not_received", ["não recebi", "nao recebi", "not received", "还没收到", "未收到", "没收到"]),
    ("wrong_item", ["errado", "wrong item", "商品错误", "发错"]),
    ("not_as_described", ["diferente", "não corresponde", "not as described", "与描述不符"]),
    ("customs_tax", ["alfândega", "imposto", "taxa", "海关", "关税"]),
    ("address_issue", ["endereço", "address", "地址"]),
    ("changed_mind", ["arrepend", "changed my mind", "不想要", "反悔"]),
]


def extract_complaint(ticket: dict, review_score: str | None = None) -> dict[str, Any]:
    """返回 {type, demand, evidence, seller_fault, confidence, method}。"""
    message = (ticket.get("buyer_message") or "").lower()
    ctype = "other"
    for name, keys in _PATTERNS:
        if any(k in message for k in keys):
            ctype = name
            break

    score = None
    if review_score:
        try:
            score = int(float(review_score))
        except (TypeError, ValueError):
            score = None

    # 没有关键词但有差评：按"商品有问题"处理，置信度更低
    confidence = 0.8 if ctype != "other" else 0.3
    if ctype == "other" and score is not None and score <= 2:
        ctype, confidence = "damaged", 0.4

    demand = "refund_full"
    if any(k in message for k in ("parcial", "partial", "部分退款")):
        demand = "refund_partial"
    elif any(k in message for k in ("troca", "reship", "换货")):
        demand = "reship"

    return {
        "type": ctype,
        "demand": demand,
        "evidence": ["message"],
        "seller_fault": ctype in {"damaged", "wrong_item", "defective", "not_as_described"},
        "confidence": confidence,
        "method": "heuristic",  # TODO: 换成 LLM 结构化抽取
    }
