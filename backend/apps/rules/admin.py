from django.contrib import admin

from apps.rules.models import Rule


@admin.register(Rule)
class RuleAdmin(admin.ModelAdmin):
    """规则维护后台：运营可直接在此新增版本、置为 superseded。"""

    list_display = (
        "rule_id",
        "version",
        "platform",
        "country",
        "category",
        "effect",
        "status",
        "is_placeholder",
        "effective_from",
    )
    list_filter = ("platform", "country", "status", "effect", "is_placeholder")
    search_fields = ("rule_id", "title", "text")
    ordering = ("platform", "country", "rule_id", "-version")
