"""导入 Olist 商品类目，并映射"耐用品 / 非耐用品"。

用法：
    python manage.py import_products --file ..\\data\\raw\\olist_products_dataset.csv
    python manage.py import_products --file ... --dry-run
"""
from __future__ import annotations

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.tickets.models import ProductAttr
from apps.tickets.services.durability import classify


class Command(BaseCommand):
    help = "导入商品类目并生成耐用品属性（biz_product_attr）"

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="olist_products_dataset.csv 路径")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"找不到文件：{path}")

        rows: list[ProductAttr] = []
        stats = {"total": 0, "durable": 0, "non_durable": 0, "unknown": 0}
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                pid = (row.get("product_id") or "").strip()
                if not pid:
                    continue
                category = (row.get("product_category_name") or "").strip()[:64]
                durable = classify(category)
                stats["total"] += 1
                if durable is True:
                    stats["durable"] += 1
                elif durable is False:
                    stats["non_durable"] += 1
                else:
                    stats["unknown"] += 1
                rows.append(
                    ProductAttr(
                        product_id=pid[:64],
                        category=category,
                        is_durable=durable,
                        source=ProductAttr.Source.CATEGORY_RULE,
                    )
                )

        ratio = (stats["durable"] + stats["non_durable"]) / max(stats["total"], 1)
        summary = (
            f"商品 {stats['total']}：耐用品 {stats['durable']}，非耐用品 {stats['non_durable']}，"
            f"未知 {stats['unknown']}（覆盖率 {ratio:.1%}）"
        )
        if opts["dry_run"]:
            self.stdout.write(f"（dry-run，未写库）{summary}")
            for obj in rows[:3]:
                self.stdout.write(f"  {obj.product_id[:12]} {obj.category or '(空)'} -> {obj.is_durable}")
            return

        ProductAttr.objects.bulk_create(
            rows,
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["product_id"],
            update_fields=["category", "is_durable", "source"],
        )
        self.stdout.write(self.style.SUCCESS(summary))
