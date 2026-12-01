"""只读数据访问：从 PG 取工单、时间线、金额和规则。"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import psycopg

from app.engine.refund import Item, Payment
from app.engine.verdict import RuleSpec


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


@dataclass
class TicketData:
    id: int
    ticket_no: str
    platform: str
    country: str
    opened_at: Any
    buyer_message: str
    buyer_lang: str
    events: list[dict]
    items: list[Item]
    payments: list[Payment]
    seller_id: str | None = None
    is_durable: bool | None = None   # 来自 biz_product_attr（类目映射），None 表示未知
    category: str | None = None

    @property
    def review_score(self) -> str | None:
        for ev in self.events:
            payload = ev.get("payload") or {}
            score = payload.get("review_score")
            if score:
                return str(score)
        return None


class PgRepo:
    def __init__(self, database_url: str):
        self.dsn = _dsn(database_url)
    def load_ticket(self, ticket_id: int) -> TicketData | None:
        with psycopg.connect(self.dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                select id, ticket_no, platform, country, opened_at, buyer_message, buyer_lang
                from biz.biz_ticket where id = %s
                """,
                (ticket_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            tid, tno, platform, country, opened_at, message, lang = row

            cur.execute(
                """
                select event_type, occurred_at, payload
                from biz.biz_timeline_event where ticket_id = %s order by occurred_at
                """,
                (tid,),
            )
            events = [
                {"event_type": et, "occurred_at": at, "payload": payload or {}}
                for et, at, payload in cur.fetchall()
            ]

            cur.execute(
                """
                select order_item_id, price, freight_value, seller_id
                from biz.biz_order_item where ticket_id = %s order by order_item_id
                """,
                (tid,),
            )
            items: list[Item] = []
            seller_id: str | None = None
            for oid, price, freight, seller in cur.fetchall():
                items.append(Item(int(oid), Decimal(price), Decimal(freight)))
                if seller_id is None and seller:
                    seller_id = seller

            cur.execute(
                "select payment_type, payment_value from biz.biz_payment where ticket_id = %s order by seq",
                (tid,),
            )
            payments = [Payment(ptype, Decimal(value)) for ptype, value in cur.fetchall()]

            # 商品属性：取该工单任一可用行项目的耐用品标记
            cur.execute("select product_id from biz.biz_order_item where ticket_id = %s", (tid,))
            product_ids = [r[0] for r in cur.fetchall() if r[0]]
            is_durable: bool | None = None
            category: str | None = None
            if product_ids:
                cur.execute(
                    """
                    select pa.is_durable, pa.category
                    from biz.biz_product_attr pa
                    where pa.product_id = any(%s) and pa.is_durable is not null
                    order by pa.product_id
                    limit 1
                    """,
                    (product_ids,),
                )
                attr = cur.fetchone()
                if attr:
                    is_durable, category = bool(attr[0]), attr[1]

        return TicketData(
            id=tid, ticket_no=tno, platform=platform, country=country,
            opened_at=opened_at, buyer_message=message or "", buyer_lang=lang or "pt",
            events=events, items=items, payments=payments, seller_id=seller_id,
            is_durable=is_durable, category=category,
        )
    def load_rules(self, rule_ids: list[str] | None = None) -> list[RuleSpec]:
        sql = """
            select rule_id, version, title, effect, condition, priority, action, category,
                   source_url, kind, grants_refund, critical, blocks_refund
            from biz.biz_rule
            where is_placeholder = false and status = 'active' and condition <> '{}'::jsonb
        """
        params: tuple = ()
        if rule_ids:
            sql += " and rule_id = any(%s)"
            params = (rule_ids,)
        sql += " order by priority"

        with psycopg.connect(self.dsn) as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return [
                RuleSpec(
                    rule_id=rid, version=ver, title=title or "", effect=effect,
                    condition=cond or {}, priority=prio, action=action or "",
                    category=category or "", source_url=url or "", kind=kind or "judge",
                    grants_refund=bool(grants), critical=bool(critical),
                    blocks_refund=bool(blocks),
                )
                for rid, ver, title, effect, cond, prio, action, category, url, kind, grants, critical, blocks in cur.fetchall()
            ]
    def pending_ticket_ids(self, limit: int = 10) -> list[int]:
        with psycopg.connect(self.dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                select t.id from biz.biz_ticket t
                where exists (select 1 from biz.biz_order_item i where i.ticket_id = t.id)
                  and exists (select 1 from biz.biz_payment p where p.ticket_id = t.id)
                order by t.id limit %s
                """,
                (limit,),
            )
            return [r[0] for r in cur.fetchall()]
