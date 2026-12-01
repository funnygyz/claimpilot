"""LangGraph 判定编排：加载 → 抽取 → 事实 → 检索 → 判定 → 金额 → 话术 → 分流。

只有抽取和话术调模型；节点异常写入 errors 后继续，不中断整单。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.config import Settings
from app.engine.facts import build_facts, missing_keys
from app.engine.refund import build_order_money, calc_refund
from app.engine.verdict import RuleSpec, judge
from app.graph.complaint import extract_complaint
from app.graph.state import JudgeState
from app.llm.extract import llm_extract_complaint
from app.llm.reply import compose_reply_llm, template_reply
from app.security.citations import validate_citations
from app.security.injection import scan as scan_injection
from app.security.pii import mask_pii


@dataclass
class GraphContext:
    repo: Any                 # 需要 load_ticket / load_rules 两个方法
    retriever: Any            # 需要 search(query, ...) 方法
    settings: Settings
    rules: list[RuleSpec] = field(default_factory=list)
    llm: Any = None           # ChatClient；为 None 时走启发式/模板
    categories: Any = None    # CategoryRepo；为 None 时视为"无类目例外"


def _safe(state: JudgeState, key: str, fn, default=None):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - 节点失败降级
        state.setdefault("errors", []).append(f"{key}: {type(exc).__name__}: {exc}")
        return default


def route_by_risk(
    amount: float,
    status: str = "eligible",
    confidence: float = 1.0,
    settings: Settings | None = None,
) -> dict[str, str]:
    """三档分流（纯函数，便于单测）：金额阈值 + 状态 + 抽取置信度。"""
    s = settings or get_settings()
    if status == "unknown":
        return {"route": "manual", "risk": "high"}
    if amount < s.auto_refund_limit:
        route, risk = "auto", "low"
    elif amount < s.manual_refund_limit:
        route, risk = "suggest", "medium"
    else:
        route, risk = "manual", "high"
    if confidence < 0.5:
        route, risk = "manual", "high"
    return {"route": route, "risk": risk}


def _timed(name: str, fn):
    """包一层节点耗时记录（trace 可选，未传时不产生开销）。"""

    def wrapped(state: JudgeState):
        trace = state.get("trace")
        if trace is None:
            return fn(state)
        with trace.span(name):
            return fn(state)

    wrapped.__name__ = name
    return wrapped


def build_graph(ctx: GraphContext):
    s = ctx.settings

    def load_ticket(state: JudgeState) -> dict:
        ticket = _safe(state, "load_ticket", lambda: ctx.repo.load_ticket(state["ticket_id"]))
        if ticket is None:
            return {"errors": state.get("errors", []) + ["ticket not found"]}
        return {"ticket": ticket}

    def parse_complaint(state: JudgeState) -> dict:
        ticket = state.get("ticket")
        if ticket is None:
            return {}
        assume = state.get("assume") or {}
        # 调试钩子：允许用 assume.buyer_message 覆盖留言，便于演示 LLM 抽取
        message = assume.get("buyer_message") or ticket.buyer_message
        # 买家留言是不可信输入：先做注入检测，再脱敏，最后才发给模型
        injection = scan_injection(message)
        safe = mask_pii(message)
        payload = {
            "buyer_message": safe["text"],
            "platform": ticket.platform,
            "country": ticket.country,
        }
        complaint = llm_extract_complaint(payload, ctx.llm, ticket.review_score)
        if not complaint:
            complaint = extract_complaint({"buyer_message": safe["text"]}, ticket.review_score)
            complaint["method"] = "heuristic"
        complaint.update(assume)
        # 人工指定的事实视为高置信，避免继续走"低置信 → 强制人工"
        if assume.get("type"):
            complaint["confidence"] = max(float(complaint.get("confidence", 0)), 0.9)
            complaint["method"] = "manual_assumption"
        complaint["injection_suspected"] = injection["suspected"]
        complaint["injection_hits"] = injection["hits"]
        complaint["pii_masked"] = safe["masked"]
        trace = state.get("trace")
        if trace is not None:
            trace.event(
                "complaint",
                type=complaint.get("type"),
                method=complaint.get("method"),
                confidence=complaint.get("confidence"),
                injection=injection["suspected"],
                pii=bool(safe["masked"]),
            )
        return {"complaint": complaint}

    def build_facts_node(state: JudgeState) -> dict:
        ticket = state.get("ticket")
        if ticket is None:
            return {}
        money = build_order_money(ticket.items, ticket.payments)
        complaint = state.get("complaint") or {}
        category_id = getattr(ticket, "category", None)
        blocked_types: list[str] = []
        if ctx.categories is not None and category_id:
            blocked_types = list(ctx.categories.blocked_types(category_id))
        facts = build_facts(
            ticket={
                "platform": ticket.platform,
                "country": ticket.country,
                "opened_at": ticket.opened_at,
            },
            timeline_events=[
                {"event_type": e["event_type"], "occurred_at": e["occurred_at"]}
                for e in ticket.events
            ],
            order={
                "goods_total": money.goods_total,
                "freight_total": money.freight_total,
                "paid_total": money.paid_total,
                "discount_total": money.discount_total,
                "item_count": len(money.items),
                "seller_id": ticket.seller_id,
                "is_durable": (
                    complaint.get("is_durable")
                    if complaint.get("is_durable") is not None
                    else getattr(ticket, "is_durable", None)
                ),
                "is_digital": complaint.get("is_digital"),
                "is_cross_border": complaint.get("is_cross_border", False),
            },
            complaint=complaint,
            buyer={"lang": ticket.buyer_lang},
            category={"id": category_id, "blocked_types": blocked_types},
        )
        return {"facts": facts}

    def retrieve_rules(state: JudgeState) -> dict:
        ticket = state.get("ticket")
        if ticket is None:
            return {}
        complaint = state.get("complaint") or {}
        query = f"{ticket.buyer_message} {complaint.get('type', '')}".strip() or "退款"
        rows = _safe(
            state,
            "retrieve_rules",
            lambda: ctx.retriever.search(
                query,
                top_k=8,
                platform=ticket.platform,
                country=ticket.country,
                on_date=ticket.opened_at,
                include_placeholder=False,
            ),
            default=[],
        ) or []
        rule_ids = [r["rule_id"] for r in rows if r.get("rule_id")]
        candidates = ctx.repo.load_rules(rule_ids) if rule_ids else list(ctx.rules)
        # 关键规则（资格窗口）与阻断规则（超期/多次未寄回）不依赖检索命中，必须每单都参与求值
        have = {r.rule_id for r in candidates}
        candidates += [
            r for r in ctx.rules
            if (r.critical or r.blocks_refund) and r.rule_id not in have
        ]
        if not candidates:
            candidates = list(ctx.rules)
        trace = state.get("trace")
        if trace is not None:
            trace.event("retrieval", returned=len(rule_ids), candidates=len(candidates))
        return {"rule_ids": rule_ids, "candidates": candidates}

    def judge_node(state: JudgeState) -> dict:
        if state.get("ticket") is None:
            return {}  # 工单不存在：不产出判定，交给 route 走人工
        facts = state.get("facts") or {}
        candidates = state.get("candidates") or []
        verdict = judge(facts, candidates)
        trace = state.get("trace")
        if trace is not None:
            trace.event(
                "judge",
                status=verdict.status,
                matched=len(verdict.matched),
                basis=verdict.refund_basis,
            )
        return {"verdict": verdict}

    def amount_node(state: JudgeState) -> dict:
        ticket = state.get("ticket")
        verdict = state.get("verdict")
        if ticket is None:
            return {}
        money = build_order_money(ticket.items, ticket.payments)
        # 只有"符合退款"才给金额；不符合退 0，信息不足也不给金额（避免误导买家）
        result = calc_refund(money, item_ids=[]) if verdict is not None and verdict.status != "eligible" else calc_refund(money)
        trace = state.get("trace")
        if trace is not None:
            trace.event("amount", value=str(result.refund))
        return {
            "refund": {
                "amount": str(result.refund),
                "currency": "BRL",
                "cash_paid": str(money.cash_paid),
                "breakdown": result.breakdown,
            }
        }

    def reply_node(state: JudgeState) -> dict:
        ticket = state.get("ticket")
        verdict = state.get("verdict")
        refund = state.get("refund") or {}
        if ticket is None or verdict is None:
            return {"reply": ""}

        # 优先用 LLM 生成母语话术（只翻译事实句，带护栏）；失败则回退本地化模板
        text = compose_reply_llm(ticket, verdict, refund, ctx.llm)
        if text:
            return {"reply": text}

        rules = [c["rule_id"] for c in verdict.citations[:3]]
        return {"reply": template_reply(ticket, verdict, refund, rules)}

    def route_node(state: JudgeState) -> dict:
        verdict = state.get("verdict")
        refund = state.get("refund") or {}
        complaint = state.get("complaint") or {}
        # 检测到提示注入：无论判定结果如何，一律转人工
        if complaint.get("injection_suspected"):
            return {"route": "manual", "risk": "high"}
        try:
            amount = float(refund.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        decision = route_by_risk(
            amount,
            status=(verdict.status if verdict else "unknown"),
            confidence=float(complaint.get("confidence", 1.0) or 1.0),
            settings=s,
        )
        return decision

    graph = StateGraph(JudgeState)
    graph.add_node("load_ticket", _timed("load_ticket", load_ticket))
    graph.add_node("parse_complaint", _timed("parse_complaint", parse_complaint))
    graph.add_node("build_facts", _timed("build_facts", build_facts_node))
    graph.add_node("retrieve_rules", _timed("retrieve_rules", retrieve_rules))
    graph.add_node("judge", _timed("judge", judge_node))
    graph.add_node("calc_amount", _timed("calc_amount", amount_node))
    graph.add_node("compose_reply", _timed("compose_reply", reply_node))
    graph.add_node("route", _timed("route", route_node))

    graph.add_edge(START, "load_ticket")
    graph.add_edge("load_ticket", "parse_complaint")
    graph.add_edge("parse_complaint", "build_facts")
    graph.add_edge("build_facts", "retrieve_rules")
    graph.add_edge("retrieve_rules", "judge")
    graph.add_edge("judge", "calc_amount")
    graph.add_edge("calc_amount", "compose_reply")
    graph.add_edge("compose_reply", "route")
    graph.add_edge("route", END)
    return graph.compile()


def summarize(state: JudgeState) -> dict:
    """把最终状态压成对外返回的 JSON。"""
    verdict = state.get("verdict")
    return {
        "ticket_id": state.get("ticket_id"),
        "ticket_no": getattr(state.get("ticket"), "ticket_no", None),
        "complaint": state.get("complaint"),
        "facts_missing": missing_keys(state.get("facts") or {}),
        "rule_ids": state.get("rule_ids"),
        "verdict": verdict.to_dict() if verdict else None,
        "citation_issues": (
            validate_citations(verdict, state.get("candidates") or []) if verdict else []
        ),
        "refund": state.get("refund"),
        "reply": state.get("reply"),
        "route": state.get("route"),
        "risk": state.get("risk"),
        "errors": state.get("errors", []),
    }
