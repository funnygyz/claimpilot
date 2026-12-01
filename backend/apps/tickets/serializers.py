from rest_framework import serializers

from apps.tickets.models import Ticket, TimelineEvent, Verdict


class TimelineEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimelineEvent
        fields = ("id", "event_type", "occurred_at", "source", "payload")


class VerdictSerializer(serializers.ModelSerializer):
    class Meta:
        model = Verdict
        fields = (
            "status",
            "liability",
            "refund_amount",
            "currency",
            "calc_breakdown",
            "citations",
            "actions",
            "advice",
            "complaint",
            "reply",
            "facts_missing",
            "trace",
            "risk",
            "route",
            "rule_version",
            "created_at",
            "updated_at",
        )


class TicketListSerializer(serializers.ModelSerializer):
    durability = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = (
            "id",
            "ticket_no",
            "tenant_id",
            "platform",
            "country",
            "order_no",
            "buyer_lang",
            "status",
            "opened_at",
            "durability",
        )

    def get_durability(self, obj) -> str:
        if getattr(obj, "durable_count", 0) > 0:
            return "durable"
        if getattr(obj, "non_durable_count", 0) > 0:
            return "non_durable"
        return "unknown"


class TicketDetailSerializer(serializers.ModelSerializer):
    timeline = TimelineEventSerializer(many=True, read_only=True)
    verdict = VerdictSerializer(read_only=True)

    class Meta:
        model = Ticket
        fields = (
            "id",
            "ticket_no",
            "tenant_id",
            "platform",
            "country",
            "order_no",
            "buyer_message",
            "buyer_message_source",
            "buyer_lang",
            "status",
            "opened_at",
            "timeline",
            "verdict",
            "created_at",
            "updated_at",
        )
