from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.tickets.models import ProductAttr, Ticket
from apps.tickets.serializers import (
    TicketDetailSerializer,
    TicketListSerializer,
    VerdictSerializer,
)
from apps.tickets.services.judge import JudgeServiceError, judge_ticket


class TicketViewSet(viewsets.ReadOnlyModelViewSet):
    """工单接口：列表用于工作台，详情返回时间线与判定结果。

    写操作目前只有「运行判定」一个动作，统一走服务层落库并同步工单状态。
    """

    # 追加 id 作为次级排序：同一 opened_at 的工单很多（评论时间只到"日"），
    # 没有稳定的次级排序时翻页会出现重复/漏行。
    filterset_fields = ["status", "platform", "country", "tenant_id"]
    search_fields = ["ticket_no", "order_no"]

    def get_queryset(self):
        qs = (
            Ticket.objects.prefetch_related("timeline")
            .select_related("verdict")
        )

        # 耐用品标记：按工单下的商品属性计数归类（多商品时耐用品优先）
        durable_ids = ProductAttr.objects.filter(is_durable=True).values("product_id")
        non_durable_ids = ProductAttr.objects.filter(is_durable=False).values("product_id")
        qs = qs.annotate(
            durable_count=Count("items", filter=Q(items__product_id__in=durable_ids)),
            non_durable_count=Count("items", filter=Q(items__product_id__in=non_durable_ids)),
        ).order_by("-opened_at", "-id")

        durability = (self.request.query_params.get("durability") or "").strip()
        if durability == "durable":
            qs = qs.filter(durable_count__gt=0)
        elif durability == "non_durable":
            qs = qs.filter(durable_count=0, non_durable_count__gt=0)
        elif durability == "unknown":
            qs = qs.filter(durable_count=0, non_durable_count=0)
        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return TicketListSerializer
        return TicketDetailSerializer

    @action(detail=True, methods=["post"])
    def judge(self, request, pk=None):
        """对单个工单跑判定并落库。

        body: {"assume": {...}}（可选，手工给定投诉事实，演示/复核用）
        """
        ticket = self.get_object()
        assume = request.data.get("assume") or {}
        previous = ticket.status
        ticket.status = Ticket.Status.JUDGING
        ticket.save(update_fields=["status", "updated_at"])
        try:
            verdict = judge_ticket(ticket, assume=assume)
        except JudgeServiceError as exc:
            ticket.status = previous
            ticket.save(update_fields=["status", "updated_at"])
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(VerdictSerializer(verdict).data, status=status.HTTP_200_OK)
