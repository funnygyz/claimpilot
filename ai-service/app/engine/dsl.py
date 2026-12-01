"""规则条件 DSL：JSON 描述条件，解释器求值。

    {"all": [{"field": "timeline.days_since_delivered", "op": "<=", "value": 90}]}

结果为 True / False / None；事实缺失即 None，不默认成 False。
"""
from __future__ import annotations

from typing import Any

UNKNOWN = None

_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    "in": lambda a, b: a in b,
    "not_in": lambda a, b: a not in b,
    # 用于类目例外：actual 是列表，判断其中是否包含某个值
    "contains": lambda a, b: b in a,
    "not_contains": lambda a, b: b not in a,
}


class DslError(ValueError):
    """条件结构非法。"""


def _leaf(node: dict, facts: dict[str, Any], unknown_leaf: bool | None = None) -> bool | None:
    field = node.get("field")
    op = node.get("op")
    expected = node.get("value")
    if not field:
        raise DslError(f"条件缺少 field：{node}")
    if op not in _OPS and op not in ("exists", "not_exists"):
        raise DslError(f"不支持的 op：{op}")

    actual = facts.get(field)
    if op == "exists":
        return actual is not None
    if op == "not_exists":
        return actual is None
    if actual is None:
        return UNKNOWN if unknown_leaf is None else unknown_leaf  # 事实缺失 → 未知（或按调用方指定的乐观/悲观值）
    try:
        return bool(_OPS[op](actual, expected))
    except TypeError:
        # 类型不匹配（如拿字符串比数字）也视为未知，而不是崩掉
        return UNKNOWN if unknown_leaf is None else unknown_leaf


def evaluate(
    node: dict[str, Any],
    facts: dict[str, Any],
    unknown_leaf: bool | None = None,
) -> bool | None:
    """对条件树求值，返回 True / False / None。

    `unknown_leaf=True` 表示"乐观求值"：事实缺失按 True 处理，
    用于判断"这条规则是否可能成立"（过滤无关的 unknown 噪声）。
    """
    if not isinstance(node, dict) or not node:
        raise DslError(f"条件节点必须是对象：{node}")

    if node.get("always") is True:
        return True
    if "all" in node:
        results = [evaluate(n, facts, unknown_leaf) for n in node["all"]]
        if any(r is False for r in results):
            return False
        if any(r is None for r in results):
            return UNKNOWN
        return True
    if "any" in node:
        results = [evaluate(n, facts, unknown_leaf) for n in node["any"]]
        if any(r is True for r in results):
            return True
        if any(r is None for r in results):
            return UNKNOWN
        return False
    if "not" in node:
        inner = evaluate(node["not"], facts, unknown_leaf)
        return UNKNOWN if inner is None else (not inner)
    return _leaf(node, facts, unknown_leaf)


def could_apply(node: dict[str, Any], facts: dict[str, Any]) -> bool:
    """乐观求值：缺失事实按"可能成立"处理，判断规则是否值得列入"待补信息"。"""
    return evaluate(node, facts, unknown_leaf=True) is True


def evaluate_with_trace(node: dict[str, Any], facts: dict[str, Any]) -> tuple[bool | None, list[str]]:
    """求值并返回可读的判定轨迹（用于审计：说清哪条条件为真/假/未知）。"""
    trace: list[str] = []

    def walk(n: dict[str, Any], depth: int = 0) -> bool | None:
        pad = "  " * depth
        if n.get("always") is True:
            trace.append(f"{pad}always → true")
            return True
        if "all" in n:
            results = [walk(x, depth + 1) for x in n["all"]]
            out = False if any(r is False for r in results) else (UNKNOWN if any(r is None for r in results) else True)
            trace.append(f"{pad}all → {out}")
            return out
        if "any" in n:
            results = [walk(x, depth + 1) for x in n["any"]]
            out = True if any(r is True for r in results) else (UNKNOWN if any(r is None for r in results) else False)
            trace.append(f"{pad}any → {out}")
            return out
        if "not" in n:
            out = walk(n["not"], depth + 1)
            out = UNKNOWN if out is None else (not out)
            trace.append(f"{pad}not → {out}")
            return out
        out = _leaf(n, facts)
        trace.append(f"{pad}{n.get('field')} {n.get('op')} {n.get('value')} → {out}")
        return out

    result = walk(node)
    return result, trace
