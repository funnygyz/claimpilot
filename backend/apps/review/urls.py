from rest_framework.routers import DefaultRouter

from apps.review.views import ReviewTaskViewSet

router = DefaultRouter()
router.register("", ReviewTaskViewSet, basename="review")

urlpatterns = router.urls
