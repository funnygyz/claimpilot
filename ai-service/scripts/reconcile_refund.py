"""用真实订单验收退款计算。

断言：
1. 每单「整单退款」精确等于可退现金（cash_paid），差异必须 = 0.00；
2. 每单「逐件退款累加」也等于可退现金（上限吸收舍入漂移）；
3. 统计 validate() 报告的数据不一致订单数。

用法（在 ai-service 下）：
    python scripts/reconcile_refund.py --limit 200
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from collections import defaultdict
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.engine.refund import CENT, Item, Payment, build_order_money, calc_refund


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()
    s = get_settings()

    import psycopg

    with psycopg.connect(_dsn(s.database_url)) as conn, conn.cursor() as cur:
        cur.execute(
            """
            select t.id, t.ticket_no
            from biz.biz_ticket t
            where exists (select 1 from biz.biz_order_item i where i.ticket_id = t.id)
              and exists (select 1 from biz.biz_payment p where p.ticket_id = t.id)
            order by t.id
            limit %s
            """,
            (args.limit,),
        )
        tickets = cur.fetchall()
        ids = [t[0] for t in tickets]

        cur.execute(
            """
            select ticket_id, order_item_id, price, freight_value
            from biz.biz_order_item where ticket_id = any(%s)
            order by ticket_id, order_item_id
            """,
            (ids,),
        )
        items_by: dict[int, list[Item]] = defaultdict(list)
        for tid, oid, price, freight in cur.fetchall():
            items_by[tid].append(Item(oid, Decimal(price), Decimal(freight)))

        cur.execute(
            """
            select ticket_id, payment_type, payment_value
            from biz.biz_payment where ticket_id = any(%s) order by ticket_id, seq
            """,
            (ids,),
        )
        pays_by: dict[int, list[Payment]] = defaultdict(list)
        for tid, ptype, value in cur.fetchall():
            pays_by[tid].append(Payment(ptype, Decimal(value)))

    full_diffs: list[Decimal] = []
    seq_diffs: list[Decimal] = []
    issues: list[str] = []
    for tid, tno in tickets:
        order = build_order_money(items_by[tid], pays_by[tid])
        issues.extend(f"{tno}: {x}" for x in order.validate())

        full = calc_refund(order)
        full_diffs.append(abs(full.refund - order.cash_paid))

        acc = Decimal("0")
        for item in order.items:
            r = calc_refund(order, [item.order_item_id], already_refunded=acc)
            acc += r.refund
        seq_diffs.append(abs(acc - order.cash_paid))

    n = len(tickets)
    max_full = max(full_diffs) if full_diffs else Decimal("0")
    max_seq = max(seq_diffs) if seq_diffs else Decimal("0")
    print(f"核对订单：{n}")
    print(f"1) 整单退款 vs 可退现金：最大差异 {max_full}（要求 0.00）")
    print(f"2) 逐件累加 vs 可退现金：最大差异 {max_seq}（容忍 ≤ {CENT}）")
    print(f"3) validate 报告的数据问题：{len(issues)} 条")
    for x in issues[:5]:
        print("   -", x)

    ok = max_full == Decimal("0") and max_seq <= CENT
    print("结论：" + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
