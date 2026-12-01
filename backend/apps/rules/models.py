"""规则库模型（biz schema）。

同一 rule_id 可有多个版本；判历史工单时按 `opened_at` 取生效版本。
"""
from django.db import models


class Rule(models.Model):
    class Effect(models.TextChoices):
        SELLER_LIABLE = "seller_liable", "卖家责任"
        BUYER_LIABLE = "buyer_liable", "买家责任"
        CARRIER_LIABLE = "carrier_liable", "物流责任"
        EXEMPT = "exempt", "免责"

    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        ACTIVE = "active", "生效"
        SUPERSEDED = "superseded", "已被替代"

    rule_id = models.CharField("规则编号", max_length=64, db_index=True)  # R-物流-07
    version = models.CharField("版本", max_length=32, default="v1")
    platform = models.CharField("平台", max_length=32)
    country = models.CharField("国家/地区", max_length=8)
    category = models.CharField("适用类目", max_length=64, blank=True)
    title = models.CharField("标题", max_length=200)
    text = models.TextField("条款原文")
    effect = models.CharField("责任效果", max_length=32, choices=Effect.choices)
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.DRAFT
    )
    effective_from = models.DateField("生效日", null=True, blank=True)
    effective_to = models.DateField("失效日", null=True, blank=True)
    source_url = models.URLField("来源链接", blank=True)
    is_placeholder = models.BooleanField(
        "占位规则",
        default=False,
        help_text="仅用于跑通链路、无官方原文依据的规则；生产检索应过滤掉",
    )
    condition = models.JSONField("条件（DSL）", default=dict, blank=True)
    priority = models.IntegerField("优先级（越小越优先）", default=100)
    action = models.CharField("动作", max_length=64, blank=True)
    kind = models.CharField(
        "规则类型",
        max_length=16,
        choices=[("judge", "判定"), ("procedure", "过程"), ("metric", "指标")],
        default="judge",
    )
    grants_refund = models.BooleanField(
        "构成退款依据",
        default=True,
        help_text="只有该字段为真且命中，才允许判定为「符合退款」；提醒类规则置 false",
    )
    critical = models.BooleanField(
        "关键资格规则",
        default=False,
        help_text="该规则为 unknown 且可能适用时，整体状态降级为「信息不足」转人工",
    )
    blocks_refund = models.BooleanField(
        "阻断退款",
        default=False,
        help_text="该规则命中即判「不符合退款」（如超期、多次未寄回），责任按 effect 归属",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "biz_rule"
        verbose_name = "规则条款"
        verbose_name_plural = "规则条款"
        constraints = [
            models.UniqueConstraint(
                fields=["rule_id", "version"], name="uniq_rule_id_version"
            )
        ]
        indexes = [
            models.Index(fields=["platform", "country", "status"], name="idx_rule_scope"),
        ]

    def __str__(self) -> str:
        return f"{self.rule_id}@{self.version} {self.title}"
