from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ActivityView,
    CategoryViewSet,
    DailyStatsView,
    LeaderboardView,
    SummaryView,
    TaskViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("tasks", TaskViewSet, basename="task")

urlpatterns = [
    path("stats/summary/", SummaryView.as_view(), name="stats-summary"),
    path("stats/daily/", DailyStatsView.as_view(), name="stats-daily"),
    path("stats/activity/", ActivityView.as_view(), name="stats-activity"),
    path("leaderboard/", LeaderboardView.as_view(), name="leaderboard"),
    path("", include(router.urls)),
]
