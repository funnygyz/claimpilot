"""端到端判定演示：从 PG 取真实工单 → 构建 Facts → 规则求值 → 判定 + 退款金额。

投诉事实（type / seller_fault / is_durable）目前是手工假设，
用参数统一指定，便于观察"同一批工单在不同投诉事实下的判定差异"。

用法（在 ai-service 下）：
    python scripts/judge_demo.py --limit 5 --type damaged --seller-fault true --durable true
    python scripts/judge_demo.py --limit 5 --type not_received --seller-fault false
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from collections import defaultdict
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.engine.facts import build_facts, missing_keys
from app.engine.refund import Item, Payment, build_order_money, calc_refund
from app.engine.verdict import RuleSpec, judge


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def _flag(value: str) -> bool:
    return str(value).lower() in ("1", "true", "yes", "y")


def load_rules(cur) -> list[RuleSpec]:
    cur.execute(
        """
        select rule_id, version, title, effect, condition, priority, action, category, source_url, kind
        from biz.biz_rule
        where is_placeholder = false and status = 'active' and condition <> '{}'::jsonb
        order by priority
        """
    )
    rules = []
    for rid, ver, title, effect, cond, prio, action, category, url, kind in cur.fetchall():
        rules.append(
            RuleSpec(
                rule_id=rid, version=ver, title=title or "", effect=effect,
                condition=cond or {}, priority=prio, action=action or "",
                category=category or "", source_url=url or "", kind=kind or "judge",
            )
        )
    return rules


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--type", default="damaged", help="投诉类型（手工假设）")
    ap.add_argument("--seller-fault", default="true")
    ap.add_argument("--durable", default="true")
    ap.add_argument("--cross-border", default="false")
    ap.add_argument("--demand", default="refund_full")
    args = ap.parse_args()
    s = get_settings()

    import psycopg

    with psycopg.connect(_dsn(s.database_url)) as conn, conn.cursor() as cur:
        rules = load_rules(cur)
        cur.execute(
            """
            select id, ticket_no, platform, country, opened_at
            from biz.biz_ticket
            where exists (select 1 from biz.biz_order_item i where i.ticket_id = biz_ticket.id)
              and exists (select 1 from biz.biz_payment p where p.ticket_id = biz_ticket.id)
            order by id limit %s
            """,
            (args.limit,),
        )
        tickets = cur.fetchall()
        ids = [t[0] for t in tickets]

        cur.execute(
            "select ticket_id, event_type, occurred_at from biz.biz_timeline_event where ticket_id = any(%s) order by occurred_at",
            (ids,),
        )
        events: dict[int, list[dict]] = defaultdict(list)
        for tid, et, at in cur.fetchall():
            events[tid].append({"event_type": et, "occurred_at": at})

        cur.execute(
            "select ticket_id, order_item_id, price, freight_value from biz.biz_order_item where ticket_id = any(%s)",
            (ids,),
        )
        items: dict[int, list[Item]] = defaultdict(list)
        for tid, oid, price, freight in cur.fetchall():
            items[tid].append(Item(oid, Decimal(price), Decimal(freight)))

        cur.execute(
            "select ticket_id, payment_type, payment_value from biz.biz_payment where ticket_id = any(%s)",
            (ids,),
        )
        pays: dict[int, list[Payment]] = defaultdict(list)
        for tid, ptype, value in cur.fetchall():
            pays[tid].append(Payment(ptype, Decimal(value)))

    print(f"规则 {len(rules)} 条；投诉假设 type={args.type} seller_fault={args.seller_fault} durable={args.durable}")
    for tid, tno, platform, country, opened_at in tickets:
        money = build_order_money(items[tid], pays[tid])
        facts = build_facts(
            ticket={"platform": platform, "country": country, "opened_at": opened_at},
            timeline_events=events[tid],
            order={
                "goods_total": money.goods_total,
                "freight_total": money.freight_total,
                "paid_total": money.paid_total,
                "discount_total": money.discount_total,
                "item_count": len(money.items),
                "seller_id": None,
                "is_durable": _flag(args.durable),
                "is_digital": False,
                "is_cross_border": _flag(args.cross_border),
            },
            complaint={
                "type": args.type,
                "demand": args.demand,
                "evidence": ["photo"],
                "seller_fault": _flag(args.seller_fault),
            },
            buyer={"lang": "pt"},
        )
        verdict = judge(facts, rules)
        refund = calc_refund(money)

        print("\n" + "-" * 78)
        print(f"{tno[:22]} | days_since_delivered={facts['timeline.days_since_delivered']} "
              f"| ship_hours={facts['timeline.hours_paid_to_ship']}")
        print(f"  判定: {verdict.status} / 责任={verdict.liability} | 动作={verdict.actions}")
        print(f"  命中: {[m['rule_id'] for m in verdict.matched]}")
        print(f"  未知: {[u['rule_id'] for u in verdict.unknowns]}")
        print(f"  建议: {verdict.advice}")
        print(f"  应退: {refund.refund} {facts['order.currency']}（可退现金 {money.cash_paid}）")
        print(f"  缺失事实: {missing_keys(facts)[:4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
