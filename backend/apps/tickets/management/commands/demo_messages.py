"""给没有留言的工单补充演示文本（中/英/葡），并标记 synthetic。

用法：
    python manage.py demo_messages --dry-run --limit 10
    python manage.py demo_messages --langs zh,en
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.tickets.models import Ticket

# 场景 × 语言。句子刻意写得像真实买家：口语、带一点情绪、不写订单号。
TEMPLATES: dict[str, dict[str, str]] = {
    "damaged": {
        "zh": "收到的商品是坏的，外包装也压扁了，照片我已经上传，要求退款。",
        "en": "The item arrived broken and the box was crushed. I uploaded photos, please refund.",
        "pt": "O produto chegou quebrado e a caixa amassada. Enviei fotos, quero o reembolso.",
    },
    "wrong_item": {
        "zh": "发错货了，收到的不是我下单的那款，麻烦尽快处理。",
        "en": "You sent the wrong item. This is not what I ordered, please fix it.",
        "pt": "Recebi o produto errado, não é o que eu pedi. Preciso de uma solução.",
    },
    "missing_parts": {
        "zh": "包裹里少了配件，东西装不起来，这个怎么处理？",
        "en": "There are missing parts in the package, I can't assemble it. What now?",
        "pt": "Faltam peças no pacote, não consigo montar o produto. Como resolvo?",
    },
    "not_as_described": {
        "zh": "颜色和页面描述的完全不一样，跟图片差距太大，申请退货。",
        "en": "The color is completely different from the description and photos. I want to return it.",
        "pt": "A cor é totalmente diferente do anúncio e das fotos. Quero devolver.",
    },
    "not_received": {
        "zh": "物流显示已送达，但我根本没收到，麻烦查一下派送记录。",
        "en": "Tracking says delivered but I never received it. Please check the delivery record.",
        "pt": "O rastreio diz entregue, mas não recebi nada. Verifiquem a entrega, por favor.",
    },
    "late_delivery": {
        "zh": "比预计时间晚了快两周才到，已经错过使用时间了。",
        "en": "It arrived almost two weeks later than estimated, too late for what I needed.",
        "pt": "Chegou quase duas semanas depois do prazo, já passou do momento que eu precisava.",
    },
    "changed_mind": {
        "zh": "买错型号了，商品还没拆封，不想要了，可以退吗？",
        "en": "I ordered the wrong model. It's still sealed, can I return it?",
        "pt": "Comprei o modelo errado, ainda está lacrado. Posso devolver?",
    },
    "customs": {
        "zh": "包裹被海关扣住了，还要我额外缴税，这笔费用应该谁承担？",
        "en": "The parcel is held at customs and they want extra tax. Who should pay this?",
        "pt": "O pacote está retido na alfândega e cobraram imposto. Quem deve pagar isso?",
    },
}

# 低分订单在这些场景里轮换，避免所有差评都长一个样
LOW_SCORE_SCENARIOS = ("damaged", "wrong_item", "missing_parts", "not_as_described")
# 高分/无评分订单也要有投诉，覆盖"物流慢""买错""收到的和描述不符""显示签收但没收到"
HIGH_SCORE_SCENARIOS = ("late_delivery", "changed_mind", "not_as_described", "not_received")


def pick_scenario(score: int | None, delivered: bool, has_shipped: bool, idx: int) -> str:
    if not delivered:
        return "customs" if has_shipped and idx % 5 == 0 else "not_received"
    if score is not None and score <= 3:
        return LOW_SCORE_SCENARIOS[idx % len(LOW_SCORE_SCENARIOS)]
    return HIGH_SCORE_SCENARIOS[idx % len(HIGH_SCORE_SCENARIOS)]


class Command(BaseCommand):
    help = "给没有留言的工单补中/英/葡演示留言（标记为 synthetic）"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=0, help="最多处理多少单，0 表示全部")
        parser.add_argument("--langs", default="zh,en,pt", help="语言轮换，逗号分隔")
        parser.add_argument("--dry-run", action="store_true", help="只打印样例，不写库")
        parser.add_argument("--overwrite", action="store_true", help="重新生成已有的 synthetic 留言")

    def handle(self, *args, **opts):
        langs = [x.strip() for x in opts["langs"].split(",") if x.strip()]
        if not langs or any(x not in {"zh", "en", "pt"} for x in langs):
            self.stderr.write("langs 只能是 zh/en/pt 的组合")
            return

        sources = [Ticket.MessageSource.NONE]
        if opts["overwrite"]:
            sources.append(Ticket.MessageSource.SYNTHETIC)
        qs = (
            Ticket.objects.filter(buyer_message_source__in=sources)
            .prefetch_related("timeline")
            .order_by("id")
        )
        tickets = list(qs[: opts["limit"]] if opts["limit"] else qs)
        if not tickets:
            self.stdout.write("没有需要补留言的工单")
            return

        # 中文权重高一些：演示主要在中文环境看
        weighted = {1: ["zh"], 2: ["zh", "en"], 3: ["zh", "zh", "en", "pt"]}.get(len(langs), langs)
        stats: dict[tuple[str, str], int] = {}
        samples: list[str] = []

        for idx, ticket in enumerate(tickets):
            score = None
            delivered = has_shipped = False
            for ev in ticket.timeline.all():
                if ev.event_type == "delivered":
                    delivered = True
                elif ev.event_type in ("shipped", "picked_up"):
                    has_shipped = True
                raw = (ev.payload or {}).get("review_score")
                if raw and score is None:
                    try:
                        score = int(float(raw))
                    except (TypeError, ValueError):
                        pass

            # 语言按行号轮换；场景按"每几种语言一组"轮换，避免两者被同一个 idx 绑定
            lang = weighted[idx % len(weighted)]
            scenario = pick_scenario(score, delivered, has_shipped, idx // len(weighted))
            message = TEMPLATES[scenario][lang]

            ticket.buyer_message = message
            ticket.buyer_lang = lang
            ticket.buyer_message_source = Ticket.MessageSource.SYNTHETIC
            stats[(lang, scenario)] = stats.get((lang, scenario), 0) + 1
            if len(samples) < 6:
                samples.append(f"[{lang}/{scenario}] {message}")

        if opts["dry_run"]:
            self.stdout.write(f"将要更新 {len(tickets)} 单（dry-run，未写库）")
            for line in samples:
                self.stdout.write("  " + line)
            return

        with transaction.atomic():
            Ticket.objects.bulk_update(
                tickets, ["buyer_message", "buyer_lang", "buyer_message_source"], batch_size=500
            )

        self.stdout.write(self.style.SUCCESS(f"已更新 {len(tickets)} 单的演示留言"))
        for (lang, scenario), n in sorted(stats.items()):
            self.stdout.write(f"  {lang:<3} {scenario:<16} {n}")
        for line in samples:
            self.stdout.write("  样例 " + line)
