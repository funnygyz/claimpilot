"""批量判定命令：把待判定工单跑一遍并落库。

用法：
    python manage.py judge_tickets --limit 20
    python manage.py judge_tickets --limit 5 --all
    python manage.py judge_tickets --ticket-no OL-xxx
"""
from django.core.management.base import BaseCommand

from apps.tickets.models import Ticket
from apps.tickets.services.judge import JudgeServiceError, judge_ticket


class Command(BaseCommand):
    help = "调用 AI 服务批量判定并写入 biz_verdict"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=10)
        parser.add_argument("--all", action="store_true", help="不限于待判定状态")
        parser.add_argument("--ticket-no", help="只判定指定工单号")

    def handle(self, *args, **opts):
        if opts["ticket_no"]:
            tickets = list(Ticket.objects.filter(ticket_no=opts["ticket_no"]))
        else:
            qs = Ticket.objects.order_by("id")
            if not opts["all"]:
                qs = qs.filter(status=Ticket.Status.PENDING)
            tickets = list(qs[: opts["limit"]])

        if not tickets:
            self.stdout.write("没有需要判定的工单")
            return

        ok = failed = 0
        for ticket in tickets:
            try:
                verdict = judge_ticket(ticket)
                ok += 1
                self.stdout.write(
                    f"{ticket.ticket_no[:24]} → {verdict.status} / {verdict.liability} / "
                    f"{verdict.refund_amount} {verdict.currency} / {verdict.route}"
                )
            except JudgeServiceError as exc:
                failed += 1
                self.stderr.write(f"{ticket.ticket_no[:24]} → 失败：{exc}")

        self.stdout.write(
            self.style.SUCCESS(f"完成：成功 {ok}，失败 {failed}，共 {len(tickets)} 单")
        )
