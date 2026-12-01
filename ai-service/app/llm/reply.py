"""话术生成：代码拼事实句，LLM 只做多语言翻译，再校验金额、条款、禁用词和长度。

校验不过回退到本地化模板。
"""
from __future__ import annotations

import re
from typing import Any

from app.llm.client import ChatClient, LLMError

LANG_NAME = {"pt": "葡萄牙语", "es": "西班牙语", "en": "英语", "zh": "中文"}
BANNED_PHRASES = (
    "保证", "一定", "百分百", "百分之百", "肯定能", "包退",
    "guarantee", "guaranteed", "com certeza", "certamente", "garantido", "sin duda",
)
MAX_CHARS = 400

SYSTEM_PROMPT = """你是跨境电商平台的客服译者。
任务：把给定的中文事实句翻译并润色成指定语言。

硬性要求：
1. 只翻译，不允许增加、删除、推断任何事实；
2. 金额数字、币种、条款编号必须原样保留（金额里的 18.12 可写成 18,12）；
3. 不得使用承诺性表述（保证、一定、百分百、guarantee、com certeza…）；
4. 不超过 120 词；
5. 不要提及"模型""系统""规则引擎"等内部实现。"""

USER_TEMPLATE = """目标语言：{lang}
中文事实句：
\"\"\"{sentence}\"\"\""""

# 各语言的兜底模板（LLM 不可用/护栏不通过时使用）
TEMPLATES = {
    "pt": (
        "Olá! Seu pedido {tno} foi aprovado. O reembolso de {amount} {currency} será "
        "devolvido pelo mesmo meio de pagamento em até 5 dias úteis. (Base: {rules})"
    ),
    "es": (
        "¡Hola! Tu pedido {tno} fue aprobado. El reembolso de {amount} {currency} se "
        "devolverá por el mismo medio de pago en un plazo de 5 días hábiles. (Base: {rules})"
    ),
    "en": (
        "Hi! Your order {tno} has been approved. The refund of {amount} {currency} will "
        "be returned via the original payment method within 5 business days. (Based on: {rules})"
    ),
    "zh": (
        "您好，订单 {tno} 已通过审核，将退款 {amount} {currency}，原路退回，"
        "3–5 个工作日内到账。（依据：{rules}）"
    ),
}


def _violates(text: str) -> str | None:
    low = text.lower()
    for phrase in BANNED_PHRASES:
        if phrase in low:
            return phrase
    return None


def _digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", str(value))


def build_fact_sentence(verdict: Any, refund: dict, ticket_no: str, rules: list[str]) -> str:
    """中文事实句：只包含判定状态、金额、条款、时限。"""
    amount = refund.get("amount", "0")
    currency = refund.get("currency", "BRL")
    refs = "、".join(rules) if rules else "无"
    if verdict.status == "eligible":
        return (
            f"订单 {ticket_no} 已通过审核，将退款 {amount} {currency}，"
            f"原路退回，3 到 5 个工作日内到账。依据条款：{refs}。"
        )
    if verdict.status == "unknown":
        return (
            f"订单 {ticket_no} 仍在核实中，需补充材料，请于 48 小时内回复；"
            f"逾期将按现有材料判定。依据条款：{refs}。"
        )
    return (
        f"订单 {ticket_no} 暂不符合退款条件，如需申诉请在收到结果后 30 天内提出。"
        f"依据条款：{refs}。"
    )


def template_reply(ticket: Any, verdict: Any, refund: dict, rules: list[str]) -> str:
    lang = getattr(ticket, "buyer_lang", "zh") or "zh"
    tpl = TEMPLATES.get(lang, TEMPLATES["zh"])
    return tpl.format(
        tno=getattr(ticket, "ticket_no", ""),
        amount=refund.get("amount", "0"),
        currency=refund.get("currency", "BRL"),
        rules="、".join(rules) if rules else "-",
    )


def compose_reply_llm(
    ticket: Any,
    verdict: Any,
    refund: dict,
    client: ChatClient | None,
) -> str | None:
    """返回 LLM 生成的话术；任何护栏不通过返回 None（调用方回退模板）。"""
    if client is None or verdict is None:
        return None

    rules = [c["rule_id"] for c in verdict.citations[:3]]
    sentence = build_fact_sentence(
        verdict, refund, getattr(ticket, "ticket_no", ""), rules
    )
    lang = LANG_NAME.get(getattr(ticket, "buyer_lang", "zh"), "中文")
    user = USER_TEMPLATE.format(lang=lang, sentence=sentence)

    try:
        raw = client.chat(
            [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
            max_tokens=300,
        )
    except LLMError:
        return None

    text = raw.strip().strip('"').strip()
    if not text or len(text) > MAX_CHARS:
        return None
    if _violates(text):
        return None
    # 金额必须原样出现（允许千分位/小数逗号差异）
    if _digits(refund.get("amount", "")) not in _digits(text):
        return None
    # 条款编号必须出现；没有就补上可追溯的尾巴
    if rules and not any(r in text for r in rules):
        text = f"{text} ({' / '.join(rules)})"
    return text
