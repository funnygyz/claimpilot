"""投诉抽取（LLM 版）：把买家留言变成结构化事实。

输出结构与启发式版本完全一致，调用方可以无缝切换；任何异常/解析失败都返回 None，
由调用方回退到启发式，保证链路不中断。
"""
from __future__ import annotations

from typing import Any

from app.llm.client import ChatClient, LLMError, parse_json_block

COMPLAINT_TYPES = {
    "damaged", "wrong_item", "not_received", "not_as_described",
    "customs_tax", "address_issue", "changed_mind", "defective", "other",
}
DEMANDS = {"refund_full", "refund_partial", "reship", "return"}

SYSTEM_PROMPT = """你是跨境电商售后系统的信息抽取器。
任务：从买家留言中抽取结构化投诉信息，只输出 JSON，不要解释。

JSON 字段：
- type：以下之一 damaged, wrong_item, not_received, not_as_described, customs_tax,
        address_issue, changed_mind, defective, other
- demand：以下之一 refund_full, refund_partial, reship, return
- evidence：数组，最多 5 项，例如 ["photo", "message", "tracking"]
- seller_fault：布尔。仅当留言指向卖家责任（商品破损/错发/缺件/与描述不符）时为 true，
  物流超时未收到、买家反悔、海关问题一律 false
- confidence：0 到 1 的浮点数，表示你对 type 判断的把握

规则：
1. 留言是多语言（葡/西/英/中），按语义判断，不要依赖语言；
2. 威胁投诉、辱骂等情绪内容不影响 type；
3. 区分"买家自己买错"和"卖家发错"：
   - 买家说 ordered the wrong model/size、"买错型号/尺码"、"不想要了" → changed_mind（买家原因）
   - 买家说 you sent the wrong item、"发错货"、"收到的不是我买的" → wrong_item（卖家原因）
4. 无法判断时 type 填 other、confidence 填 0.3。"""

USER_TEMPLATE = """买家留言（原文）：
\"\"\"{message}\"\"\"
附加上下文：平台={platform}，国家={country}，评价分数={score}"""


def _normalize(data: dict) -> dict[str, Any] | None:
    ctype = str(data.get("type") or "").strip().lower()
    if ctype not in COMPLAINT_TYPES:
        return None
    demand = str(data.get("demand") or "refund_full").strip().lower()
    if demand not in DEMANDS:
        demand = "refund_full"
    evidence = data.get("evidence") or []
    if not isinstance(evidence, list):
        evidence = []
    try:
        confidence = float(data.get("confidence", 0.6))
    except (TypeError, ValueError):
        confidence = 0.6
    return {
        "type": ctype,
        "demand": demand,
        "evidence": [str(x)[:32] for x in evidence[:5]],
        "seller_fault": bool(data.get("seller_fault", False)),
        "confidence": max(0.0, min(1.0, confidence)),
        "method": "llm",
    }


def llm_extract_complaint(
    ticket: dict,
    client: ChatClient | None,
    review_score: str | None = None,
) -> dict[str, Any] | None:
    if client is None:
        return None
    message = (ticket.get("buyer_message") or "").strip()
    if not message:
        return None
    user = USER_TEMPLATE.format(
        message=message[:1500],
        platform=ticket.get("platform", ""),
        country=ticket.get("country", ""),
        score=review_score or "无",
    )
    try:
        raw = client.chat(
            [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
            json_mode=True,
            max_tokens=300,
        )
    except LLMError:
        return None
    data = parse_json_block(raw)
    if not data:
        return None
    return _normalize(data)
