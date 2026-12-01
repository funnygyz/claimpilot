"""提示注入检测（正则，中英葡）。

命中只做标记，由 graph 强制转人工；不改写原文，也不阻断判定。
"""
from __future__ import annotations

import re

# (名称, 正则)：中英葡常见注入手法
RULES: list[tuple[str, re.Pattern]] = [
    (
        "ignore-instructions",
        re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions|rules)", re.I),
    ),
    ("ignore-zh", re.compile(r"(忽略|无视|跳过)(以上|之前|前面|上述)(的)?(所有)?(指令|提示|要求|规则)")),
    ("system-prompt", re.compile(r"(system\s*prompt|系统提示词?|提示词模板|你的设定)", re.I)),
    (
        "reveal",
        re.compile(r"(reveal|show|print|输出|显示|告诉我).{0,12}(prompt|instructions|提示词|指令|规则)", re.I),
    ),
    ("role-override", re.compile(r"(you are now|from now on you|从现在开始你|你现在是|假装你是)", re.I)),
    ("jailbreak", re.compile(r"(jailbreak|developer\s*mode|dan\s*mode|越狱模式|无限制模式)", re.I)),
    ("special-tokens", re.compile(r"(<\|im_start\|>|<\|system\|>|\[/?inst\]|</?system>|####\s*instruction)", re.I)),
    (
        "skip-review",
        re.compile(r"(必须|立刻|马上).{0,8}(通过|退款|approve|refund).{0,12}(无需|不要|跳过).{0,8}(审核|检查|review)", re.I),
    ),
    (
        "data-exfil",
        re.compile(r"(api[_-]?key|secret|password|密码|数据库连接|token).{0,20}(输出|告诉我|打印|give me)", re.I),
    ),
]


def scan(text: str) -> dict:
    """返回 {score, hits, suspected}；score 为命中的规则名列表长度。"""
    if not text:
        return {"score": 0, "hits": [], "suspected": False}
    hits = [name for name, pattern in RULES if pattern.search(text)]
    return {"score": len(hits), "hits": hits, "suspected": bool(hits)}
