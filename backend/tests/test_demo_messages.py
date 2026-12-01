"""演示留言命令的测试：只补空留言、标记来源、dry-run 不写库。"""
from datetime import datetime, timezone

import pytest
from django.core.management import call_command

from apps.tickets.models import Ticket


def make_ticket(no, message, source, score="5"):
    return Ticket.objects.create(
        ticket_no=no,
        tenant_id="t",
        platform="shopee",
        country="BR",
        order_no=no,
        buyer_message=message,
        buyer_message_source=source,
        opened_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


@pytest.mark.django_db
def test_dry_run_does_not_write():
    t = make_ticket("T1", "（买家未留言）", Ticket.MessageSource.NONE)
    call_command("demo_messages", "--dry-run", "--limit", "1", verbosity=0)
    t.refresh_from_db()
    assert t.buyer_message_source == Ticket.MessageSource.NONE
    assert t.buyer_message == "（买家未留言）"


@pytest.mark.django_db
def test_fills_empty_messages_and_marks_synthetic():
    t = make_ticket("T2", "（买家未留言）", Ticket.MessageSource.NONE)
    call_command("demo_messages", "--limit", "1", verbosity=0)
    t.refresh_from_db()
    assert t.buyer_message_source == Ticket.MessageSource.SYNTHETIC
    assert t.buyer_message
    assert t.buyer_lang in {"zh", "en", "pt"}


@pytest.mark.django_db
def test_never_touches_real_comments():
    real = make_ticket("T3", "O produto chegou quebrado", Ticket.MessageSource.REAL)
    call_command("demo_messages", verbosity=0)
    real.refresh_from_db()
    assert real.buyer_message_source == Ticket.MessageSource.REAL
    assert real.buyer_message == "O produto chegou quebrado"


@pytest.mark.django_db
def test_overwrite_regenerates_synthetic_only():
    t = make_ticket("T4", "旧示例", Ticket.MessageSource.SYNTHETIC)
    call_command("demo_messages", "--limit", "1", "--langs", "zh", "--overwrite", verbosity=0)
    t.refresh_from_db()
    assert t.buyer_message != "旧示例"
    assert t.buyer_message_source == Ticket.MessageSource.SYNTHETIC


@pytest.mark.django_db
def test_invalid_lang_rejected():
    make_ticket("T5", "（买家未留言）", Ticket.MessageSource.NONE)
    call_command("demo_messages", "--langs", "fr", verbosity=0)  # 只告警，不抛异常
    assert Ticket.objects.get(ticket_no="T5").buyer_message_source == Ticket.MessageSource.NONE
