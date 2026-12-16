from collections import Counter
from datetime import datetime, time, timedelta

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

from .filters import TaskFilter
from .models import Category, Task
from .serializers import (
    CategorySerializer,
    DailyStatsSerializer,
    SummarySerializer,
    TaskSerializer,
)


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
