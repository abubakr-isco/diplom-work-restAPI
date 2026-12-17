from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from tasks.models import Category, Task
from users.models import Friendship

User = get_user_model()

DEMO_USERNAME = "demo"
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "DemoPass!2026"

SECOND_USERNAME = "second"
SECOND_EMAIL = "second@example.com"
SECOND_PASSWORD = "SecondPass!2026"


class Command(BaseCommand):
    help = (
        "Создаёт тестовых пользователей demo и second с категориями и задачами "
        "(12 задач у demo, 2 задачи у second). Команда идемпотентна."
    )

    def handle(self, *args, **options):
        today = timezone.localdate()

        def local_noon(days_ago):
            target = today - timedelta(days=days_ago)
            moment = datetime.combine(target, time(hour=12, minute=0))
            return timezone.make_aware(moment, timezone.get_current_timezone())

        demo = self._ensure_user(DEMO_USERNAME, DEMO_EMAIL, DEMO_PASSWORD)
        second = self._ensure_user(SECOND_USERNAME, SECOND_EMAIL, SECOND_PASSWORD)

        demo_categories = {
            name: self._ensure_category(demo, name)
            for name in ("Учёба", "Работа", "Спорт")
        }
        second_categories = {
            name: self._ensure_category(second, name)
            for name in ("Личное",)
        }

        # (title, description, category, status, priority, deadline offset in days, completed days ago)
        demo_tasks = [
            (
                "Повторить тему ORM",
                "Глава 3 и практика: запросы, select_related, агрегации.",
                demo_categories["Учёба"],
                Task.Status.TODO,
                Task.Priority.HIGH,
                4,
                None,
            ),
            (
                "Подготовить отчёт по практике",
                "Собрать скриншоты, описать архитектуру и выводы.",
                demo_categories["Учёба"],
                Task.Status.IN_PROGRESS,
                Task.Priority.HIGH,
                1,
                None,
            ),
            (
                "Сдать лабораторную работу",
                "Отчёт уже написан, осталась защита.",
                demo_categories["Учёба"],
                Task.Status.IN_PROGRESS,
                Task.Priority.MEDIUM,
                -2,
                None,
            ),
            (
                "Купить продукты",
                "Молоко, хлеб, овощи и кофе.",
                None,
                Task.Status.TODO,
                Task.Priority.LOW,
                0,
                None,
            ),
            (
                "Оплатить интернет",
                "Проверить тариф и оплатить до конца месяца.",
                None,
                Task.Status.TODO,
                Task.Priority.MEDIUM,
                -1,
                None,
            ),
            (
                "Разобрать почту",
                "Ответить на письма преподавателя и руководителя практики.",
                demo_categories["Работа"],
                Task.Status.TODO,
                Task.Priority.LOW,
                2,
                None,
            ),
            (
                "Сверстать страницу прогресса",
                "Кольцо выполнения и график по дням на фронтенде.",
                demo_categories["Работа"],
                Task.Status.IN_PROGRESS,
                Task.Priority.HIGH,
                6,
                None,
            ),
            (
                "Обновить портфолио",
                "Добавить описание дипломного проекта и ссылку на репозиторий.",
                demo_categories["Работа"],
                Task.Status.DONE,
                Task.Priority.MEDIUM,
                5,
                0,
            ),
            (
                "Сделать зарядку",
                "20 минут растяжки и лёгких упражнений.",
                demo_categories["Спорт"],
                Task.Status.DONE,
                Task.Priority.LOW,
                0,
                0,
            ),
            (
                "Пробежка 5 км",
                "Спокойный темп, потом растяжка.",
                demo_categories["Спорт"],
                Task.Status.DONE,
                Task.Priority.MEDIUM,
                -1,
                3,
            ),
            (
                "Записаться к врачу",
                "Плановый осмотр на следующей неделе.",
                None,
                Task.Status.DONE,
                Task.Priority.HIGH,
                -2,
                10,
            ),
            (
                "Прочитать главу книги",
                "40 страниц перед сном.",
                demo_categories["Учёба"],
                Task.Status.DONE,
                Task.Priority.LOW,
                -5,
                21,
            ),
        ]

        for title, description, category, task_status, priority, deadline_offset, completed_days_ago in demo_tasks:
            completed_at = (
                local_noon(completed_days_ago)
                if task_status == Task.Status.DONE and completed_days_ago is not None
                else None
            )
            Task.objects.update_or_create(
                user=demo,
                title=title,
                defaults={
                    "description": description,
                    "category": category,
                    "status": task_status,
                    "priority": priority,
                    "deadline": today + timedelta(days=deadline_offset),
                    "completed_at": completed_at,
                },
            )

        second_tasks = [
            (
                "Чужая задача 1",
                "Видна только пользователю second.",
                second_categories["Личное"],
                Task.Status.TODO,
                Task.Priority.HIGH,
                -1,
                None,
            ),
            (
                "Чужая задача 2",
                "Выполненная задача второго пользователя.",
                second_categories["Личное"],
                Task.Status.DONE,
                Task.Priority.MEDIUM,
                -3,
                0,
            ),
        ]

        for title, description, category, task_status, priority, deadline_offset, completed_days_ago in second_tasks:
            completed_at = (
                local_noon(completed_days_ago)
                if task_status == Task.Status.DONE and completed_days_ago is not None
                else None
            )
            Task.objects.update_or_create(
                user=second,
                title=title,
                defaults={
                    "description": description,
                    "category": category,
                    "status": task_status,
                    "priority": priority,
                    "deadline": today + timedelta(days=deadline_offset),
                    "completed_at": completed_at,
                },
            )

        friendship, _ = Friendship.objects.get_or_create(
            from_user=demo,
            to_user=second,
            defaults={
                "status": Friendship.Status.ACCEPTED,
                "accepted_at": timezone.now(),
            },
        )
        if friendship.status != Friendship.Status.ACCEPTED:
            friendship.status = Friendship.Status.ACCEPTED
            friendship.accepted_at = timezone.now()
            friendship.save(update_fields=["status", "accepted_at"])

        self.stdout.write(self.style.SUCCESS("Тестовые данные готовы."))
        self.stdout.write(f"Тестовый пользователь: {DEMO_USERNAME} / {DEMO_PASSWORD}")
        self.stdout.write(f"Второй пользователь:   {SECOND_USERNAME} / {SECOND_PASSWORD}")
        self.stdout.write("У пользователя demo 12 задач: 4 todo, 3 in_progress, 5 done, 2 просроченные.")
        self.stdout.write("demo и second — друзья (для проверки лидерборда).")

    def _ensure_user(self, username, email, password):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )
        if user.email != email:
            user.email = email
        user.set_password(password)
        user.save()
        if created:
            self.stdout.write(f"Создан пользователь {username}")
        return user

    def _ensure_category(self, user, name):
        category, _ = Category.objects.get_or_create(user=user, name=name)
        return category
