"""PII 脱敏：把联系方式、证件号替换成占位符。

用在哪：买家留言要发给外部 LLM，发之前先脱敏；
数据库里保留原文（业务需要），但不把原文送出去。
"""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}")),
    ("CPF", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("CN_MOBILE", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("BR_PHONE", re.compile(r"(?:\+?55[\s-]?)?\(?\d{2}\)?[\s-]?9?\d{4}[\s-]?\d{4}(?!\d)")),
]


def mask_pii(text: str) -> dict:
    """返回 {text, masked}；masked 为各类型命中次数。"""
    if not text:
        return {"text": "", "masked": {}}
    masked: dict[str, int] = {}
    result = text
    for name, pattern in PATTERNS:
        result, count = pattern.subn(f"[{name}]", result)
        if count:
            masked[name] = masked.get(name, 0) + count
    return {"text": result, "masked": masked}
