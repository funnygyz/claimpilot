"""导入 Olist 公开数据集：orders.csv（+ 可选 reviews.csv）。

用法：
    python manage.py import_olist --orders data/raw/olist_orders_dataset.csv
    python manage.py import_olist --orders ... --reviews data/raw/olist_order_reviews_dataset.csv --limit 500
    python manage.py import_olist --orders ... --dry-run

特性：
- 幂等：按 ticket_no upsert，重复执行不会产生重复工单；
- 时间线可重算：每次都重建该工单的 biz_timeline_event；
- 缺列不报错：Olist 字段名固定，但允许 reviews 缺省。
"""
from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.tickets.models import OrderItem, Payment, Ticket, TimelineEvent
from apps.tickets.services.timeline import build_timeline


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return timezone.make_aware(datetime.strptime(value, fmt))
        except ValueError:
            continue
    return None


def load_reviews(path: Path) -> dict[str, dict]:
    """order_id -> {score, comment, created_at}（同一订单取最新一条）。"""
    by_order: dict[str, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            oid = (row.get("order_id") or "").strip()
            if not oid:
                continue
            created = parse_dt(row.get("review_creation_date"))
            prev = by_order.get(oid)
            if prev is None or (created and prev["created_at"] and created > prev["created_at"]):
                by_order[oid] = {
                    "score": (row.get("review_score") or "").strip(),
                    "comment": (row.get("review_comment_message") or "").strip(),
                    "created_at": created,
                }
    return by_order


def load_items(path: Path) -> dict[str, list[dict]]:
    """order_id -> 行项目列表（price / freight_value / seller_id / 最晚发货时间）。"""
    out: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            oid = (row.get("order_id") or "").strip()
            if not oid:
                continue
            try:
                item = {
                    "order_item_id": int(row.get("order_item_id") or 0),
                    "product_id": (row.get("product_id") or "")[:64],
                    "seller_id": (row.get("seller_id") or "")[:64],
                    "price": Decimal(row.get("price") or "0"),
                    "freight_value": Decimal(row.get("freight_value") or "0"),
                    "shipping_limit_at": parse_dt(row.get("shipping_limit_date")),
                }
            except (ValueError, InvalidOperation):
                continue
            out.setdefault(oid, []).append(item)
    return out


def load_payments(path: Path) -> dict[str, list[dict]]:
    """order_id -> 支付流水列表。"""
    out: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            oid = (row.get("order_id") or "").strip()
            if not oid:
                continue
            try:
                pay = {
                    "seq": int(row.get("payment_sequential") or 1),
                    "payment_type": (row.get("payment_type") or "")[:32],
                    "installments": int(row.get("payment_installments") or 1),
                    "payment_value": Decimal(row.get("payment_value") or "0"),
                }
            except (ValueError, InvalidOperation):
                continue
            out.setdefault(oid, []).append(pay)
    return out


class Command(BaseCommand):
    help = "导入 Olist 订单 CSV，生成工单与时间线事件"

    def add_arguments(self, parser):
        parser.add_argument("--orders", required=True, help="orders.csv 路径")
        parser.add_argument("--reviews", help="reviews.csv 路径（可选）")
        parser.add_argument("--items", help="order_items.csv 路径（可选，金额分摊必需）")
        parser.add_argument("--payments", help="order_payments.csv 路径（可选，实付金额必需）")
        parser.add_argument("--limit", type=int, default=0, help="最多导入多少条（0 = 全部）")
        parser.add_argument("--dry-run", action="store_true", help="只解析不写库")
        parser.add_argument("--platform", default="olist")
        parser.add_argument("--country", default="BR")
        parser.add_argument("--tenant", default="olist-demo")
        parser.add_argument(
            "--status",
            default="delivered,shipped,canceled",
            help="只导入这些订单状态（逗号分隔；all = 全部）",
        )
        parser.add_argument(
            "--only-with-comment",
            action="store_true",
            help="只导入有文字评论的订单（做演示数据时用）",
        )
        parser.add_argument("--verbose-every", type=int, default=5000, help="每 N 行打印进度")
        parser.add_argument(
            "--sla-ship-hours", type=float, default=48.0,
            help="发货时效（小时），超过记 late_ship；巴西物流建议 72",
        )
        parser.add_argument(
            "--return-window-days", type=float, default=7.0,
            help="售后窗口（天），从妥投起算",
        )

    def handle(self, *args, **opts):
        orders_path = Path(opts["orders"])
        if not orders_path.exists():
            raise CommandError(f"找不到 orders.csv：{orders_path}")

        reviews = {}
        if opts["reviews"]:
            rp = Path(opts["reviews"])
            if not rp.exists():
                raise CommandError(f"找不到 reviews.csv：{rp}")
            reviews = load_reviews(rp)

        item_map: dict[str, list[dict]] = {}
        if opts["items"]:
            ip = Path(opts["items"])
            if not ip.exists():
                raise CommandError(f"找不到 order_items.csv：{ip}")
            item_map = load_items(ip)

        payment_map: dict[str, list[dict]] = {}
        if opts["payments"]:
            pp = Path(opts["payments"])
            if not pp.exists():
                raise CommandError(f"找不到 order_payments.csv：{pp}")
            payment_map = load_payments(pp)

        allowed = None
        if opts["status"].strip().lower() != "all":
            allowed = {s.strip() for s in opts["status"].split(",") if s.strip()}

        created = updated = skipped = scanned = 0
        items_saved = payments_saved = 0
        # utf-8-sig：兼容 Kaggle 导出的带 BOM 文件，也兼容无 BOM
        with orders_path.open(encoding="utf-8-sig", newline="") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                scanned += 1
                if opts["limit"] and created + updated >= opts["limit"]:
                    break
                if opts["verbose_every"] and scanned % opts["verbose_every"] == 0:
                    self.stdout.write(
                        f"  已扫描 {scanned} 行，导入 {created + updated} 条…"
                    )

                order_no = (row.get("order_id") or "").strip()
                if allowed and (row.get("order_status") or "").strip() not in allowed:
                    skipped += 1
                    continue

                paid = parse_dt(row.get("order_approved_at")) or parse_dt(
                    row.get("order_purchase_timestamp")
                )
                shipped = parse_dt(row.get("order_delivered_carrier_date"))
                delivered = parse_dt(row.get("order_delivered_customer_date"))
                expected = parse_dt(row.get("order_estimated_delivery_date"))

                if not order_no or not paid:
                    skipped += 1
                    continue

                review = reviews.get(order_no, {})
                if opts["only_with_comment"] and not review.get("comment"):
                    skipped += 1
                    continue
                dispute = review.get("created_at") or delivered or paid
                message = review.get("comment") or "（买家未留言；数据来源于 Olist 公开数据集）"

                timeline = build_timeline(
                    {"paid": paid, "shipped": shipped, "delivered": delivered,
                     "dispute_opened": dispute},
                    sla_ship_hours=opts["sla_ship_hours"],
                    return_window_days=opts["return_window_days"],
                    expected_delivery=expected,
                )

                if opts["dry_run"]:
                    created += 1
                    continue

                with transaction.atomic():
                    ticket, is_new = Ticket.objects.update_or_create(
                        ticket_no=f"OL-{order_no}"[:64],
                        defaults={
                            "tenant_id": opts["tenant"],
                            "platform": opts["platform"],
                            "country": opts["country"],
                            "order_no": order_no[:64],
                            "buyer_message": message,
                            "buyer_message_source": (
                                Ticket.MessageSource.REAL if review.get("comment") else Ticket.MessageSource.NONE
                            ),
                            "buyer_lang": "pt",
                            "status": Ticket.Status.PENDING,
                            "opened_at": dispute,
                        },
                    )
                    ticket.timeline.all().delete()
                    TimelineEvent.objects.bulk_create(
                        [
                            TimelineEvent(
                                ticket=ticket,
                                event_type=e["event_type"],
                                occurred_at=e["occurred_at"],
                                source=e["source"],
                                payload={
                                    "durations_hours": timeline.durations_hours,
                                    "anomalies": timeline.anomalies,
                                    "window": timeline.window,
                                    "review_score": review.get("score", ""),
                                },
                            )
                            for e in timeline.events
                        ]
                    )

                    items = item_map.get(order_no) or []
                    if items:
                        ticket.items.all().delete()
                        OrderItem.objects.bulk_create(
                            [OrderItem(ticket=ticket, **it) for it in items], batch_size=500
                        )
                        items_saved += len(items)

                    pays = payment_map.get(order_no) or []
                    if pays:
                        ticket.payments.all().delete()
                        Payment.objects.bulk_create(
                            [Payment(ticket=ticket, **p) for p in pays], batch_size=500
                        )
                        payments_saved += len(pays)
                if is_new:
                    created += 1
                else:
                    updated += 1

        mode = "（dry-run，未写库）" if opts["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"完成{mode}：扫描 {scanned} 行，创建 {created}，更新 {updated}，"
                f"跳过 {skipped}，reviews {len(reviews)} 条，"
                f"行项目 {items_saved} 条，支付 {payments_saved} 条"
            )
        )
