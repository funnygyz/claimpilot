"""写入占位规则（is_placeholder=True），仅供检索与判定调试。

用法：python manage.py seed_rules [--dry-run]
"""
from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand

from apps.rules.models import Rule

EFFECTIVE_FROM = date(2024, 1, 1)

RULES = [
    ("R-时效-01", "v1", "shopee", "BR", "", "48 小时发货时效",
     "卖家应在买家付款成功后 48 小时内完成发货并产生揽收记录。", "seller_liable"),
    ("R-时效-02", "v1", "shopee", "BR", "", "预售商品时效例外",
     "商品详情页标注预售的订单，发货时效按页面承诺执行，不适用 48 小时规则。", "exempt"),
    ("R-物流-07", "v1", "shopee", "BR", "", "物流超时免责",
     "妥投时间超过 10 个工作日的在途破损，卖家可主张物流责任并免责。", "carrier_liable"),
    ("R-质量-02", "v1", "shopee", "BR", "", "商品破损责任与运费",
     "商品存在破损、缺件、功能故障的，卖家承担退款及来回运费。", "seller_liable"),
    ("R-类目-11", "v1", "shopee", "BR", "fragile", "易碎类目包装要求",
     "易碎类目商品须使用加固包装，未加固导致的破损不予免责。", "seller_liable"),
    ("R-类目-12", "v1", "shopee", "BR", "fresh", "生鲜类目不支持无理由退货",
     "生鲜、冷藏冷冻类商品不支持 7 天无理由退货，质量问题除外。", "exempt"),
    ("R-退货-03", "v1", "shopee", "BR", "", "七天无理由退货",
     "非例外类目、商品未拆封且不影响二次销售的，买家可在妥投后 7 天内申请无理由退货。", "seller_liable"),
    ("R-举证-01", "v1", "shopee", "BR", "", "买家举证要求",
     "主张商品破损的，买家需提供能体现破损部位的清晰照片或视频，否则判定为信息不足。", "buyer_liable"),
    ("R-欺诈-01", "v1", "shopee", "BR", "", "异常退款行为",
     "同一买家 90 天内退款申请超过 5 次且成功率异常偏高的，转人工复核。", "seller_liable"),
    ("R-平台-05", "v1", "shopee", "BR", "", "平台介入后的处置",
     "平台已介入并作出裁决的工单，以平台裁决为准，系统仅做记录与归档。", "exempt"),
]


class Command(BaseCommand):
    help = "写入手工整理的示例规则（幂等）"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        created = updated = 0
        for rule_id, version, platform, country, category, title, text, effect in RULES:
            if opts["dry_run"]:
                created += 1
                continue
            _, is_new = Rule.objects.update_or_create(
                rule_id=rule_id,
                version=version,
                defaults={
                    "platform": platform,
                    "country": country,
                    "category": category,
                    "title": title,
                    "text": text,
                    "effect": effect,
                    "status": Rule.Status.ACTIVE,
                    "effective_from": EFFECTIVE_FROM,
                    "source_url": "",
                    "is_placeholder": True,
                },
            )
            created += int(is_new)
            updated += int(not is_new)

        mode = "（dry-run）" if opts["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(
            f"规则{mode}：新增 {created}，更新 {updated}，共 {len(RULES)} 条"
        ))
