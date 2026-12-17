from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Friendship(models.Model):
    """Заявка в друзья или подтверждённая дружба между двумя пользователями."""

    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает подтверждения"
        ACCEPTED = "accepted", "Друзья"

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_friendships",
        verbose_name="Отправитель",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_friendships",
        verbose_name="Получатель",
    )
    status = models.CharField(
        "Статус",
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    accepted_at = models.DateTimeField("Принята", null=True, blank=True)

    class Meta:
        verbose_name = "Дружба"
        verbose_name_plural = "Друзья"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["from_user", "to_user"],
                name="unique_friendship_direction",
            ),
            models.CheckConstraint(
                condition=~Q(from_user=F("to_user")),
                name="friendship_not_self",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.from_user} → {self.to_user} ({self.get_status_display()})"

    def other_user(self, user):
        """Второй участник дружбы относительно указанного пользователя."""
        return self.from_user if self.to_user_id == user.pk else self.to_user
