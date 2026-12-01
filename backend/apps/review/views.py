from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.review.models import ReviewTask
from apps.review.serializers import ReviewTaskSerializer


class ReviewTaskViewSet(viewsets.ReadOnlyModelViewSet):
    """人工复核队列：领取与给出结论。

    状态机：pending → in_progress → done（done 后不可再改）。
    """

    queryset = ReviewTask.objects.select_related("ticket", "assignee").order_by("-created_at")
    serializer_class = ReviewTaskSerializer
    filterset_fields = ["status", "reason", "decision"]
    search_fields = ["ticket__ticket_no"]

    @action(detail=True, methods=["post"])
    def claim(self, request, pk=None):
        task = self.get_object()
        if task.status == ReviewTask.Status.DONE:
            return Response(
                {"detail": "任务已完成，不能重复领取"}, status=status.HTTP_400_BAD_REQUEST
            )
        task.status = ReviewTask.Status.IN_PROGRESS
        if request.user.is_authenticated:
            task.assignee = request.user
        task.save(update_fields=["status", "assignee", "updated_at"])
        return Response(self.get_serializer(task).data)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        task = self.get_object()
        if task.status == ReviewTask.Status.DONE:
            return Response(
                {"detail": "任务已完成，不能重复复核"}, status=status.HTTP_400_BAD_REQUEST
            )
        decision = request.data.get("decision")
        if decision not in ReviewTask.Decision.values:
            return Response(
                {"detail": f"decision 必须是 {list(ReviewTask.Decision.values)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        task.status = ReviewTask.Status.DONE
        task.decision = decision
        task.note = (request.data.get("note") or "")[:2000]
        task.decided_at = timezone.now()
        if request.user.is_authenticated and task.assignee is None:
            task.assignee = request.user
        task.save(
            update_fields=["status", "decision", "note", "decided_at", "assignee", "updated_at"]
        )
        return Response(self.get_serializer(task).data)
