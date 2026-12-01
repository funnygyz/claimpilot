"""工单与判定结果模型（biz schema）。

时间统一存 UTC；`opened_at` 是纠纷发生时间，判规则版本时用它，不用当前时间。
"""
from django.db import models


class Ticket(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "待判定"
        JUDGING = "judging", "判定中"
        AUTO = "auto", "自动处置"
        SUGGEST = "suggest", "建议处置"
        MANUAL = "manual", "待人工审批"
        CLOSED = "closed", "已关闭"

    class MessageSource(models.TextChoices):
        REAL = "real", "真实评论"
        SYNTHETIC = "synthetic", "示例（合成）"
        NONE = "none", "无留言"

    ticket_no = models.CharField("工单号", max_length=64, unique=True)
    tenant_id = models.CharField("租户/店铺", max_length=64, db_index=True)
    platform = models.CharField("平台", max_length=32)
    country = models.CharField("国家/地区", max_length=8)
    order_no = models.CharField("订单号", max_length=64, db_index=True)
    buyer_message = models.TextField("买家留言（原始语言，视为不可信输入）")
    buyer_message_source = models.CharField(
        "留言来源",
        max_length=12,
        choices=MessageSource.choices,
        default=MessageSource.NONE,
        help_text="Olist 评论原文=real；为空工单补齐的演示文本=synthetic",
    )
    buyer_lang = models.CharField("买家语言", max_length=8, default="pt")
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.PENDING
    )
    opened_at = models.DateTimeField("纠纷发生时间")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "biz_ticket"
        ordering = ["-opened_at"]
        verbose_name = "工单"
        verbose_name_plural = "工单"
        indexes = [
            models.Index(fields=["tenant_id", "status"], name="idx_ticket_tenant_status"),
            models.Index(fields=["platform", "country"], name="idx_ticket_platform_country"),
        ]

    def __str__(self) -> str:
        return f"{self.ticket_no} ({self.platform}/{self.country})"


class TimelineEvent(models.Model):
    """订单/物流事件。缺失事件要显式标记，判定时不能靠猜。"""

    ticket = models.ForeignKey(
        Ticket, related_name="timeline", on_delete=models.CASCADE, verbose_name="工单"
    )
    event_type = models.CharField("事件类型", max_length=32)  # created/paid/shipped/delivered...
    occurred_at = models.DateTimeField("发生时间（UTC）")
    source = models.CharField("数据来源", max_length=32, default="order")
    payload = models.JSONField("原始载荷", default=dict, blank=True)

    class Meta:
        db_table = "biz_timeline_event"
        ordering = ["occurred_at"]
        verbose_name = "时间线事件"
        verbose_name_plural = "时间线事件"


class Verdict(models.Model):
    class Liability(models.TextChoices):
        SELLER = "seller", "卖家责任"
        BUYER = "buyer", "买家责任"
        CARRIER = "carrier", "物流责任"
        PLATFORM = "platform", "平台责任"
        UNKNOWN = "unknown", "信息不足"

    class Risk(models.TextChoices):
        LOW = "low", "低"
        MEDIUM = "medium", "中"
        HIGH = "high", "高"

    class Route(models.TextChoices):
        AUTO = "auto", "自动"
        SUGGEST = "suggest", "建议"
        MANUAL = "manual", "强制人工"

    class Status(models.TextChoices):
        ELIGIBLE = "eligible", "符合退款"
        INELIGIBLE = "ineligible", "不符合"
        UNKNOWN = "unknown", "信息不足"

    ticket = models.OneToOneField(
        Ticket, related_name="verdict", on_delete=models.CASCADE, verbose_name="工单"
    )
    status = models.CharField(
        "判定状态", max_length=16, choices=Status.choices, default=Status.UNKNOWN
    )
    liability = models.CharField(
        "责任归属", max_length=16, choices=Liability.choices, default=Liability.UNKNOWN
    )
    refund_amount = models.DecimalField("应退金额", max_digits=12, decimal_places=2, default=0)
    currency = models.CharField("币种", max_length=8, default="BRL")
    calc_breakdown = models.JSONField("金额计算式", default=dict, blank=True)
    citations = models.JSONField("条款引用", default=list, blank=True)
    actions = models.JSONField("处置动作", default=list, blank=True)
    advice = models.JSONField("过程建议", default=list, blank=True)
    complaint = models.JSONField("投诉抽取结果", default=dict, blank=True)
    reply = models.TextField("买家话术", blank=True)
    facts_missing = models.JSONField("缺失事实", default=list, blank=True)
    trace = models.JSONField("判定轨迹", default=dict, blank=True)
    risk = models.CharField("风险", max_length=8, choices=Risk.choices, default=Risk.MEDIUM)
    route = models.CharField("分流", max_length=8, choices=Route.choices, default=Route.MANUAL)
    rule_version = models.CharField("规则版本", max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "biz_verdict"
        verbose_name = "判定结果"
        verbose_name_plural = "判定结果"


class ProductAttr(models.Model):
    """商品属性：目前只用于判定"耐用品 / 非耐用品"（决定 30 天还是 90 天窗口）。

    来源优先用 Olist 的商品类目映射（category_rule），无法映射的留 NULL，
    表示"未知"——判定层会因此转人工，而不是默认成某个值。
    """

    class Source(models.TextChoices):
        CATEGORY_RULE = "category_rule", "类目规则"
        MANUAL = "manual", "人工标注"
        DEFAULT = "default", "默认值"

    product_id = models.CharField("商品 ID", max_length=64, unique=True)
    category = models.CharField("类目（葡语原名）", max_length=64, blank=True)
    is_durable = models.BooleanField("耐用品", null=True, blank=True)
    source = models.CharField("来源", max_length=16, choices=Source.choices, default=Source.CATEGORY_RULE)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "biz_product_attr"
        verbose_name = "商品属性"
        verbose_name_plural = "商品属性"

    def __str__(self) -> str:
        return f"{self.product_id[:12]} {self.category} durable={self.is_durable}"


class OrderItem(models.Model):
    """订单行项目：退款金额的分摊基数（商品价、运费、卖家、类目来源）。"""

    ticket = models.ForeignKey(        Ticket, related_name="items", on_delete=models.CASCADE, verbose_name="工单"
    )
    order_item_id = models.IntegerField("行号")
    product_id = models.CharField("商品 ID", max_length=64)
    seller_id = models.CharField("卖家 ID", max_length=64, blank=True)
    price = models.DecimalField("商品金额", max_digits=12, decimal_places=2)
    freight_value = models.DecimalField("运费", max_digits=12, decimal_places=2, default=0)
    shipping_limit_at = models.DateTimeField("最晚发货时间", null=True, blank=True)

    class Meta:
        db_table = "biz_order_item"
        ordering = ["ticket_id", "order_item_id"]
        verbose_name = "订单行项目"
        verbose_name_plural = "订单行项目"
        constraints = [
            models.UniqueConstraint(fields=["ticket", "order_item_id"], name="uniq_item_per_ticket")
        ]

    def __str__(self) -> str:
        return f"{self.ticket_id}#{self.order_item_id} {self.price}"


class Payment(models.Model):
    """支付流水：判断实付金额、优惠总额与退款上限。"""

    ticket = models.ForeignKey(
        Ticket, related_name="payments", on_delete=models.CASCADE, verbose_name="工单"
    )
    seq = models.IntegerField("支付序号")
    payment_type = models.CharField("支付方式", max_length=32)
    installments = models.IntegerField("分期数", default=1)
    payment_value = models.DecimalField("支付金额", max_digits=12, decimal_places=2)

    class Meta:
        db_table = "biz_payment"
        ordering = ["ticket_id", "seq"]
        verbose_name = "支付流水"
        verbose_name_plural = "支付流水"
        constraints = [
            models.UniqueConstraint(fields=["ticket", "seq"], name="uniq_payment_per_ticket")
        ]

    def __str__(self) -> str:
        return f"{self.ticket_id}#{self.seq} {self.payment_value}"
