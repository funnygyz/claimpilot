from django.contrib import admin

from apps.tickets.models import OrderItem, Payment, Ticket, TimelineEvent, Verdict


class TimelineInline(admin.TabularInline):
    model = TimelineEvent
    extra = 0


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


class VerdictInline(admin.StackedInline):
    model = Verdict
    extra = 0
    can_delete = False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_no", "tenant_id", "platform", "country", "status", "opened_at")
    list_filter = ("status", "platform", "country")
    search_fields = ("ticket_no", "order_no", "buyer_message")
    date_hierarchy = "opened_at"
    inlines = [TimelineInline, OrderItemInline, PaymentInline, VerdictInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(Verdict)
class VerdictAdmin(admin.ModelAdmin):
    list_display = ("ticket", "liability", "refund_amount", "risk", "route", "created_at")
    list_filter = ("liability", "risk", "route")
