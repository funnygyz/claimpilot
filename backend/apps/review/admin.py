from django.contrib import admin

from apps.review.models import ReviewTask


@admin.register(ReviewTask)
class ReviewTaskAdmin(admin.ModelAdmin):
    """复核工作台：用 Django Admin 承载，省掉一整套后台页面开发。"""

    list_display = ("ticket", "reason", "status", "decision", "assignee", "created_at")
    list_filter = ("status", "reason", "decision")
    search_fields = ("ticket__ticket_no", "note")
    autocomplete_fields = ()
    raw_id_fields = ("ticket", "assignee")
    readonly_fields = ("created_at",)
