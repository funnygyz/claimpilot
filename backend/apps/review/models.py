"""人工复核任务（biz schema）。

判定转人工时创建；状态 pending → in_progress → done，done 后不可再改。
"""
from django.conf import settings
from django.db import models

from apps.tickets.models import Ticket


class ReviewTask(models.Model):
    class Reason(models.TextChoices):
        AMOUNT_THRESHOLD = "amount_threshold", "金额超阈值"
        LOW_CONFIDENCE = "low_confidence", "置信度低"
        UNKNOWN = "unknown", "信息不足"
        CATEGORY_EXCEPTION = "category_exception", "类目例外"
        INJECTION_SUSPECTED = "injection_suspected", "疑似注入"

    class Status(models.TextChoices):
        PENDING = "pending", "待复核"
        IN_PROGRESS = "in_progress", "复核中"
        DONE = "done", "已完成"

    class Decision(models.TextChoices):
        APPROVED = "approved", "同意判定"
        REJECTED = "rejected", "驳回判定"
        MODIFIED = "modified", "修改后通过"

    ticket = models.ForeignKey(
        Ticket, related_name="review_tasks", on_delete=models.CASCADE, verbose_name="工单"
    )
    reason = models.CharField("转人工原因", max_length=32, choices=Reason.choices)
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.PENDING
    )
    decision = models.CharField(
        "复核结论", max_length=16, choices=Decision.choices, blank=True
    )
    note = models.TextField("复核备注", blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="review_tasks",
        verbose_name="复核人",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    decided_at = models.DateTimeField("完成时间", null=True, blank=True)

    class Meta:
        db_table = "biz_review_task"
        ordering = ["-created_at"]
        verbose_name = "复核任务"
        verbose_name_plural = "复核任务"
        indexes = [models.Index(fields=["status", "reason"], name="idx_review_status")]

    def __str__(self) -> str:
        return f"Review#{self.pk} {self.ticket.ticket_no} ({self.get_reason_display()})"
