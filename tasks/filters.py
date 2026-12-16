import django_filters
from django.db.models import Q
from django.utils import timezone

from .models import Task


class TaskFilter(django_filters.FilterSet):
    """Фильтры, поиск и сортировка списка задач."""

    status = django_filters.ChoiceFilter(choices=Task.Status.choices)
    priority = django_filters.NumberFilter(field_name="priority", min_value=1, max_value=3)
    category = django_filters.NumberFilter(field_name="category_id", min_value=1)
    overdue = django_filters.ChoiceFilter(
        choices=(("true", "true"), ("false", "false")),
        method="filter_overdue",
    )
    search = django_filters.CharFilter(method="filter_search")
    ordering = django_filters.OrderingFilter(
        fields=(
            ("deadline", "deadline"),
            ("priority", "priority"),
            ("created_at", "created_at"),
        ),
    )

    class Meta:
        model = Task
        fields = ("status", "priority", "category")

    def _overdue_q(self):
        return Q(deadline__lt=timezone.localdate()) & ~Q(status=Task.Status.DONE)

    def filter_overdue(self, queryset, name, value):
        if value == "true":
            return queryset.filter(self._overdue_q())
        return queryset.exclude(self._overdue_q())

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(title__icontains=value) | Q(description__icontains=value))
