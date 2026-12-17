from collections import Counter, defaultdict
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import Friendship

from .filters import TaskFilter
from .models import Category, Task
from .serializers import (
    ActivitySerializer,
    CategorySerializer,
    DailyStatsSerializer,
    LeaderboardSerializer,
    SummarySerializer,
    TaskSerializer,
)

User = get_user_model()


def current_streak(dates, today):
    """Длина текущей серии дней с выполненными задачами (сегодня или вчера — крайний день)."""
    if not dates:
        return 0
    day = today if today in dates else today - timedelta(days=1)
    if day not in dates:
        return 0
    count = 0
    while day in dates:
        count += 1
        day -= timedelta(days=1)
    return count


def best_streak(dates):
    """Самая длинная серия подряд идущих дней с выполненными задачами."""
    if not dates:
        return 0
    ordered = sorted(dates)
    best = 1
    run = 1
    for previous, day in zip(ordered, ordered[1:]):
        if day - previous == timedelta(days=1):
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best


@extend_schema_view(
    list=extend_schema(tags=["Категории"], summary="Список своих категорий"),
    retrieve=extend_schema(tags=["Категории"], summary="Посмотреть категорию"),
    create=extend_schema(tags=["Категории"], summary="Создать категорию"),
    partial_update=extend_schema(tags=["Категории"], summary="Изменить категорию"),
    destroy=extend_schema(tags=["Категории"], summary="Удалить категорию"),
)
class CategoryViewSet(viewsets.ModelViewSet):
    """CRUD категорий. Пользователь видит и меняет только свои категории."""

    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated]
    queryset = Category.objects.none()
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Category.objects.none()
        return Category.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TaskPagination(PageNumberPagination):
    page_size = 10


@extend_schema_view(
    list=extend_schema(
        tags=["Задачи"],
        summary="Список своих задач (по 10 на странице)",
        description=(
            "Фильтры: status, priority, category, overdue. Поиск: search (по названию и "
            "описанию). Сортировка: ordering=deadline|priority|created_at (минус — обратный "
            "порядок). Пагинация: page."
        ),
    ),
    retrieve=extend_schema(tags=["Задачи"], summary="Посмотреть задачу"),
    create=extend_schema(tags=["Задачи"], summary="Создать задачу"),
    partial_update=extend_schema(tags=["Задачи"], summary="Изменить задачу"),
    destroy=extend_schema(tags=["Задачи"], summary="Удалить задачу"),
)
class TaskViewSet(viewsets.ModelViewSet):
    """CRUD задач с фильтрами, поиском, сортировкой и пагинацией."""

    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]
    queryset = Task.objects.none()
    pagination_class = TaskPagination
    filter_backends = [DjangoFilterBackend]
    filterset_class = TaskFilter
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Task.objects.none()
        return Task.objects.filter(user=self.request.user).select_related("category")


class SummaryView(APIView):
    """GET /api/stats/summary/ — общая статистика по задачам пользователя."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Статистика"],
        summary="Общая статистика",
        responses={200: SummarySerializer},
    )
    def get(self, request):
        today = timezone.localdate()
        tasks = Task.objects.filter(user=request.user)
        data = tasks.aggregate(
            total=Count("id"),
            todo=Count("id", filter=Q(status=Task.Status.TODO)),
            in_progress=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
            done=Count("id", filter=Q(status=Task.Status.DONE)),
            overdue=Count(
                "id",
                filter=Q(deadline__lt=today) & ~Q(status=Task.Status.DONE),
            ),
        )
        total = data["total"]
        completion_rate = round(data["done"] / total * 100, 1) if total else 0

        return Response(
            {
                "total": total,
                "todo": data["todo"],
                "in_progress": data["in_progress"],
                "done": data["done"],
                "overdue": data["overdue"],
                "completion_rate": completion_rate,
            },
            status=status.HTTP_200_OK,
        )


class DailyStatsView(APIView):
    """GET /api/stats/daily/?days=7 — выполненные задачи по дням."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Статистика"],
        summary="Выполненные задачи по дням",
        parameters=[
            OpenApiParameter(
                name="days",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Количество дней от 1 до 30 (по умолчанию 7). Последний день — сегодня.",
            ),
        ],
        responses={200: DailyStatsSerializer, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        raw_days = request.query_params.get("days")
        if raw_days is None or raw_days == "":
            days = 7
        else:
            try:
                days = int(raw_days)
            except (TypeError, ValueError):
                return Response(
                    {"days": ["Параметр days должен быть целым числом от 1 до 30."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not 1 <= days <= 30:
                return Response(
                    {"days": ["Параметр days должен быть от 1 до 30."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        today = timezone.localdate()
        start_date = today - timedelta(days=days - 1)
        dates = [start_date + timedelta(days=offset) for offset in range(days)]

        start_datetime = timezone.make_aware(
            datetime.combine(start_date, time.min),
            timezone.get_current_timezone(),
        )
        completed_moments = Task.objects.filter(
            user=request.user,
            completed_at__isnull=False,
            completed_at__gte=start_datetime,
        ).values_list("completed_at", flat=True)

        counts = Counter()
        for moment in completed_moments:
            day = timezone.localtime(moment).date()
            if start_date <= day <= today:
                counts[day] += 1

        results = [
            {"date": day.isoformat(), "completed": counts.get(day, 0)} for day in dates
        ]
        return Response(
            {
                "days": days,
                "total_completed": sum(item["completed"] for item in results),
                "results": results,
            },
            status=status.HTTP_200_OK,
        )


class ActivityView(APIView):
    """GET /api/stats/activity/?days=364 — календарь активности как в GitHub."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Статистика"],
        summary="Активность по дням и серии (как в GitHub)",
        parameters=[
            OpenApiParameter(
                name="days",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "Количество дней от 1 до 365 (по умолчанию 364 — 52 недели). "
                    "Последний день — сегодня."
                ),
            ),
        ],
        responses={200: ActivitySerializer, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        raw_days = request.query_params.get("days")
        if raw_days is None or raw_days == "":
            days = 364
        else:
            try:
                days = int(raw_days)
            except (TypeError, ValueError):
                return Response(
                    {"days": ["Параметр days должен быть целым числом от 1 до 365."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not 1 <= days <= 365:
                return Response(
                    {"days": ["Параметр days должен быть от 1 до 365."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        today = timezone.localdate()
        start_date = today - timedelta(days=days - 1)

        all_counts = Counter()
        moments = Task.objects.filter(
            user=request.user,
            completed_at__isnull=False,
        ).values_list("completed_at", flat=True)
        for moment in moments:
            all_counts[timezone.localtime(moment).date()] += 1

        all_dates = set(all_counts)
        results = []
        for offset in range(days):
            day = start_date + timedelta(days=offset)
            results.append({"date": day.isoformat(), "completed": all_counts.get(day, 0)})

        total_completed = sum(item["completed"] for item in results)
        active_days = sum(1 for item in results if item["completed"] > 0)
        return Response(
            {
                "days": days,
                "total_completed": total_completed,
                "active_days": active_days,
                "current_streak": current_streak(all_dates, today),
                "best_streak": best_streak(all_dates),
                "results": results,
            },
            status=status.HTTP_200_OK,
        )


class LeaderboardView(APIView):
    """GET /api/leaderboard/?period=week|month|all — соревнование с друзьями."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Таблица лидеров среди друзей",
        parameters=[
            OpenApiParameter(
                name="period",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                enum=["week", "month", "all"],
                description=(
                    "Период соревнования: week — 7 дней, month — 30 дней, all — за всё время. "
                    "По умолчанию week."
                ),
            ),
        ],
        responses={200: LeaderboardSerializer, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        period = request.query_params.get("period") or "week"
        if period not in ("week", "month", "all"):
            return Response(
                {"period": ["Параметр period должен быть одним из: week, month, all."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        today = timezone.localdate()
        if period == "week":
            start_date = today - timedelta(days=6)
        elif period == "month":
            start_date = today - timedelta(days=29)
        else:
            start_date = None

        friend_ids = set(
            Friendship.objects.filter(
                from_user=request.user,
                status=Friendship.Status.ACCEPTED,
            ).values_list("to_user_id", flat=True)
        )
        friend_ids.update(
            Friendship.objects.filter(
                to_user=request.user,
                status=Friendship.Status.ACCEPTED,
            ).values_list("from_user_id", flat=True)
        )
        user_ids = friend_ids | {request.user.pk}
        users = list(User.objects.filter(pk__in=user_ids))

        completed_dates = defaultdict(set)
        completed_counts = Counter()
        moments = Task.objects.filter(
            user_id__in=user_ids,
            completed_at__isnull=False,
        ).values_list("user_id", "completed_at")
        for user_id, moment in moments:
            day = timezone.localtime(moment).date()
            completed_dates[user_id].add(day)
            if start_date is None or start_date <= day <= today:
                completed_counts[user_id] += 1

        aggregates = {
            row["user_id"]: row
            for row in Task.objects.filter(user_id__in=user_ids)
            .values("user_id")
            .annotate(
                total=Count("id"),
                done=Count("id", filter=Q(status=Task.Status.DONE)),
            )
        }

        entries = []
        for user in users:
            dates = completed_dates.get(user.pk, set())
            completed = completed_counts.get(user.pk, 0)
            row = aggregates.get(user.pk, {})
            total = row.get("total", 0)
            done = row.get("done", 0)
            entries.append(
                {
                    "username": user.username,
                    "is_me": user.pk == request.user.pk,
                    "completed": completed,
                    "total": total,
                    "completion_rate": round(done / total * 100, 1) if total else 0,
                    "current_streak": current_streak(dates, today),
                    "best_streak": best_streak(dates),
                }
            )

        entries.sort(
            key=lambda item: (
                -item["completed"],
                -item["completion_rate"],
                -item["current_streak"],
                item["username"].lower(),
            )
        )
        results = []
        for rank, entry in enumerate(entries, start=1):
            results.append({"rank": rank, **entry})

        return Response(
            LeaderboardSerializer({"period": period, "results": results}).data,
            status=status.HTTP_200_OK,
        )
