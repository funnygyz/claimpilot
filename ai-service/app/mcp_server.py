"""ClaimPilot MCP 服务：把判定能力暴露成工具。

    python -m app.mcp_server          # stdio，客户端拉起
    python -m app.mcp_server --http   # 本地 HTTP，默认 8002
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from decimal import Decimal

import psycopg
from fastmcp import FastMCP

from app.config import get_settings
from app.deps import get_context, get_graph
from app.engine.refund import Item, Payment
from app.graph.build import summarize
from app.observability import Trace

mcp = FastMCP(
    "ClaimPilot 售后判官",
    instructions=(
        "跨境电商售后判定工具。judge_ticket 会跑完整链路并返回结论、金额、引用；"
        "search_rules / get_rule 用于查条款；list_review_tasks 查看待人工复核队列。"
        "judge_ticket 不会写入业务库，只返回结果。"
    ),
)

DB_URL = lambda: get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")


def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _jsonable(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _ticket_payload(ticket) -> dict:
    return {
        "ticket_id": ticket.id,
        "ticket_no": ticket.ticket_no,
        "platform": ticket.platform,
        "country": ticket.country,
        "buyer_lang": ticket.buyer_lang,
        "buyer_message": ticket.buyer_message,
        "review_score": ticket.review_score,
        "category": ticket.category,
        "is_durable": ticket.is_durable,
        "seller_id": ticket.seller_id,
        "timeline": [
            {"event": e["event_type"], "at": _iso(e["occurred_at"])} for e in ticket.events
        ],
        "items": [
            {"order_item_id": i.order_item_id, "price": str(i.price), "freight": str(i.freight)}
            for i in ticket.items
        ],
        "payments": [{"type": p.payment_type, "value": str(p.value)} for p in ticket.payments],
    }


@mcp.tool
def judge_ticket(ticket_id: int, assume: dict | None = None) -> dict:
    """对工单跑完整判定：规则检索 → DSL 判定 → 退款金额 → 买家话术。

    assume 可覆盖抽取事实（如 {"type": "damaged", "is_durable": true}），通常不需要传。
    """
    graph = get_graph()
    settings = get_settings()
    trace = Trace(ticket_id=ticket_id, path=settings.trace_log_path, enabled=settings.trace_enabled)
    state = graph.invoke({"ticket_id": ticket_id, "assume": assume or {}, "trace": trace})
    out = summarize(state)
    verdict = state.get("verdict")
    record = trace.finish(
        status=getattr(verdict, "status", None),
        route=state.get("route"),
        amount=(state.get("refund") or {}).get("amount"),
        errors=state.get("errors", []),
    )
    out["trace_id"] = record["trace_id"]
    return _jsonable(out)


@mcp.tool
def get_ticket(ticket_id: int) -> dict:
    """读取工单详情：买家留言、时间线、行项目、支付流水、商品类目。"""
    ticket = get_context().repo.load_ticket(ticket_id)
    if ticket is None:
        return {"error": f"ticket {ticket_id} not found"}
    return _ticket_payload(ticket)


@mcp.tool
def search_rules(query: str, top_k: int = 5) -> dict:
    """按语义 + 关键词混合检索规则条款，返回 rule_id、标题与命中片段。"""
    ctx = get_context()
    rows = ctx.retriever.search(query, top_k=max(1, min(top_k, 20)), include_placeholder=False)
    return {
        "query": query,
        "hits": [
            {
                "rule_id": r["rule_id"],
                "version": r["version"],
                "title": r["title"],
                "score": r["score"],
                "snippet": (r["text"] or "")[:300],
            }
            for r in rows
        ],
    }


@mcp.tool
def get_rule(rule_id: str, version: str | None = None) -> dict:
    """按 rule_id 取规则全文、DSL 条件、效果标记与来源链接。"""
    rules = get_context().repo.load_rules([rule_id])
    if version:
        rules = [r for r in rules if r.version == version]
    if not rules:
        return {"error": f"rule {rule_id} not found"}
    r = rules[0]
    return {
        "rule_id": r.rule_id,
        "version": r.version,
        "title": r.title,
        "effect": r.effect,
        "kind": r.kind,
        "priority": r.priority,
        "action": r.action,
        "grants_refund": r.grants_refund,
        "critical": r.critical,
        "blocks_refund": r.blocks_refund,
        "condition": r.condition,
        "source_url": r.source_url,
    }


@mcp.tool
def list_review_tasks(status: str = "pending", limit: int = 20) -> dict:
    """查看人工复核队列（默认只看待复核）。"""
    sql = """
        select r.id, r.ticket_id, t.ticket_no, r.reason, r.status, r.decision,
               r.note, r.created_at, r.decided_at
        from biz.biz_review_task r
        join biz.biz_ticket t on t.id = r.ticket_id
        {where}
        order by r.created_at desc
        limit %s
    """
    params: list = []
    where = ""
    if status:
        where = "where r.status = %s"
        params.append(status)
    params.append(max(1, min(limit, 100)))

    with psycopg.connect(DB_URL()) as conn, conn.cursor() as cur:
        cur.execute(sql.format(where=where), params)
        rows = cur.fetchall()
    return {
        "count": len(rows),
        "tasks": [
            {
                "id": r[0],
                "ticket_id": r[1],
                "ticket_no": r[2],
                "reason": r[3],
                "status": r[4],
                "decision": r[5],
                "note": r[6],
                "created_at": _iso(r[7]),
                "decided_at": _iso(r[8]),
            }
            for r in rows
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="ClaimPilot MCP server")
    parser.add_argument("--http", action="store_true", help="用 HTTP 传输（默认 stdio）")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()
    if args.http:
        mcp.run(transport="http", host="127.0.0.1", port=args.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()
