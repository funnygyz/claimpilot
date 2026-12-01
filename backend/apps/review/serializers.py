from rest_framework import serializers

from apps.review.models import ReviewTask


class ReviewTaskSerializer(serializers.ModelSerializer):
    ticket_no = serializers.CharField(source="ticket.ticket_no", read_only=True)
    platform = serializers.CharField(source="ticket.platform", read_only=True)
    country = serializers.CharField(source="ticket.country", read_only=True)
    buyer_lang = serializers.CharField(source="ticket.buyer_lang", read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    decision_label = serializers.CharField(source="get_decision_display", read_only=True)
    assignee_name = serializers.CharField(source="assignee.username", read_only=True, default="")

    class Meta:
        model = ReviewTask
        fields = (
            "id",
            "ticket",
            "ticket_no",
            "platform",
            "country",
            "buyer_lang",
            "reason",
            "reason_label",
            "status",
            "status_label",
            "decision",
            "decision_label",
            "note",
            "assignee",
            "assignee_name",
            "created_at",
            "updated_at",
            "decided_at",
        )
        read_only_fields = fields
