from django.utils import timezone
from rest_framework import serializers

from .models import Category, Task


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Название категории не может быть пустым.")

        request = self.context.get("request")
        if request is not None and request.user.is_authenticated:
            queryset = Category.objects.filter(user=request.user, name=name)
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    "Категория с таким названием уже есть у пользователя."
                )
        return name


class TaskSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        required=False,
        allow_null=True,
    )
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "description",
            "category",
            "status",
            "priority",
            "deadline",
            "is_overdue",
            "created_at",
            "updated_at",
            "completed_at",
        )
        # user, created_at, updated_at и completed_at нельзя задать с клиента
        read_only_fields = ("id", "is_overdue", "created_at", "updated_at", "completed_at")

    def validate_deadline(self, value):
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError("Дедлайн не может быть в прошлом.")
        return value

    def validate_category(self, value):
        if value is None:
            return value
        request = self.context.get("request")
        if request is not None and value.user_id != request.user.pk:
            raise serializers.ValidationError("Категория не найдена.")
        return value

    def create(self, validated_data):
        request = self.context["request"]
        validated_data["user"] = request.user
        if validated_data.get("status") == Task.Status.DONE:
            validated_data["completed_at"] = timezone.now()
        else:
            validated_data["completed_at"] = None
        return super().create(validated_data)

    def update(self, instance, validated_data):
        new_status = validated_data.get("status", instance.status)

        if new_status == Task.Status.DONE:
            if instance.status != Task.Status.DONE or instance.completed_at is None:
                validated_data["completed_at"] = timezone.now()
        else:
            validated_data["completed_at"] = None

        return super().update(instance, validated_data)


class SummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    todo = serializers.IntegerField()
    in_progress = serializers.IntegerField()
    done = serializers.IntegerField()
    overdue = serializers.IntegerField()
    completion_rate = serializers.FloatField()


class DailyResultSerializer(serializers.Serializer):
    date = serializers.DateField()
    completed = serializers.IntegerField()


class DailyStatsSerializer(serializers.Serializer):
    days = serializers.IntegerField()
    total_completed = serializers.IntegerField()
    results = DailyResultSerializer(many=True)


class ActivitySerializer(serializers.Serializer):
    days = serializers.IntegerField()
    total_completed = serializers.IntegerField()
    active_days = serializers.IntegerField()
    current_streak = serializers.IntegerField()
    best_streak = serializers.IntegerField()
    results = DailyResultSerializer(many=True)


class LeaderboardEntrySerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    username = serializers.CharField()
    is_me = serializers.BooleanField()
    completed = serializers.IntegerField()
    total = serializers.IntegerField()
    completion_rate = serializers.FloatField()
    current_streak = serializers.IntegerField()
    best_streak = serializers.IntegerField()


class LeaderboardSerializer(serializers.Serializer):
    period = serializers.ChoiceField(choices=("week", "month", "all"))
    results = LeaderboardEntrySerializer(many=True)
