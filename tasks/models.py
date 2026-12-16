from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    """Категория задач, принадлежащая одному пользователю."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="categories",
        verbose_name="Владелец",
    )
    name = models.CharField("Название", max_length=50)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Категория"
        verbose_name_plural = "Категории"
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name"],
                name="unique_category_name_per_user",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Task(models.Model):
    """Задача пользователя с приоритетом, статусом и дедлайном."""

    class Status(models.TextChoices):
        TODO = "todo", "К выполнению"
        IN_PROGRESS = "in_progress", "В работе"
        DONE = "done", "Выполнена"

    class Priority(models.IntegerChoices):
        LOW = 1, "Низкий"
        MEDIUM = 2, "Средний"
        HIGH = 3, "Высокий"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tasks",
        verbose_name="Владелец",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
        verbose_name="Категория",
    )
    title = models.CharField("Название", max_length=200)
    description = models.TextField("Описание", blank=True, default="")
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=Status.choices,
        default=Status.TODO,
    )
    priority = models.PositiveSmallIntegerField(
        "Приоритет",
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    deadline = models.DateField("Дедлайн", null=True, blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлена", auto_now=True)
    completed_at = models.DateTimeField("Выполнена", null=True, blank=True)

    class Meta:
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "status"], name="task_user_status_idx"),
            models.Index(fields=["user", "deadline"], name="task_user_deadline_idx"),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_overdue(self) -> bool:
        """Просрочена, если дедлайн раньше сегодняшнего дня и задача не выполнена."""
        if self.deadline is None or self.status == self.Status.DONE:
            return False
        return self.deadline < timezone.localdate()
