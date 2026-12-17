import io
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from users.models import Friendship

from .models import Category, Task

User = get_user_model()


class BaseTasksAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alice", password="StrongPass!234")
        self.other_user = User.objects.create_user(username="bob", password="StrongPass!234")

        self.token = Token.objects.create(user=self.user)
        self.other_token = Token.objects.create(user=self.other_user)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.other_client = APIClient()
        self.other_client.credentials(HTTP_AUTHORIZATION=f"Token {self.other_token.key}")

        self.categories_url = reverse("category-list")
        self.tasks_url = reverse("task-list")

    def create_category(self, name="Учёба", client=None, user=None):
        client = client or self.client
        response = client.post(self.categories_url, {"name": name}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        if user is not None:
            return Category.objects.get(pk=response.data["id"])
        return response.data

    def create_task(self, client=None, **payload):
        client = client or self.client
        data = {"title": "Задача"}
        data.update(payload)
        return client.post(self.tasks_url, data, format="json")


class CategoryAPITests(BaseTasksAPITest):
    def test_categories_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(
            anonymous.get(self.categories_url).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            anonymous.post(self.categories_url, {"name": "Работа"}, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_category_crud(self):
        created = self.client.post(self.categories_url, {"name": "Учёба"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["name"], "Учёба")
        category_id = created.data["id"]

        listed = self.client.get(self.categories_url)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listed.data), 1)

        detail_url = reverse("category-detail", args=[category_id])
        self.assertEqual(self.client.get(detail_url).data["name"], "Учёба")

        updated = self.client.patch(detail_url, {"name": "Спорт"}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["name"], "Спорт")

        deleted = self.client.delete(detail_url)
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Category.objects.filter(pk=category_id).exists())

    def test_duplicate_category_name_returns_400(self):
        self.create_category("Учёба")

        response = self.client.post(self.categories_url, {"name": "Учёба"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data)

    def test_rename_to_existing_category_returns_400(self):
        first = self.create_category("Учёба")
        second = self.create_category("Работа")

        response = self.client.patch(
            reverse("category-detail", args=[second["id"]]),
            {"name": "Учёба"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            self.client.patch(
                reverse("category-detail", args=[second["id"]]),
                {"name": "Работа"},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertTrue(Category.objects.filter(pk=first["id"]).exists())

    def test_same_category_name_allowed_for_different_users(self):
        self.create_category("Учёба")
        response = self.other_client.post(self.categories_url, {"name": "Учёба"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_other_users_category_is_404(self):
        category = self.create_category("Учёба")
        detail_url = reverse("category-detail", args=[category["id"]])

        self.assertEqual(self.other_client.get(detail_url).status_code, 404)
        self.assertEqual(
            self.other_client.patch(detail_url, {"name": "Чужая"}, format="json").status_code,
            404,
        )
        self.assertEqual(self.other_client.delete(detail_url).status_code, 404)
        self.assertEqual(len(self.other_client.get(self.categories_url).data), 0)

    def test_deleting_category_keeps_tasks_without_category(self):
        category = self.create_category("Учёба")
        task_response = self.create_task(category=category["id"])
        task_id = task_response.data["id"]

        self.client.delete(reverse("category-detail", args=[category["id"]]))

        task = Task.objects.get(pk=task_id)
        self.assertIsNone(task.category)
        self.assertEqual(self.client.get(reverse("task-detail", args=[task_id])).status_code, 200)


class TaskAPITests(BaseTasksAPITest):
    def test_tasks_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(self.tasks_url).status_code, 401)
        self.assertEqual(
            anonymous.post(self.tasks_url, {"title": "Задача"}, format="json").status_code,
            401,
        )

    def test_create_task_with_defaults_and_is_overdue(self):
        response = self.create_task(title="Повторить тему ORM")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "todo")
        self.assertEqual(response.data["priority"], 2)
        self.assertEqual(response.data["description"], "")
        self.assertIsNone(response.data["completed_at"])
        self.assertIsNone(response.data["category"])
        self.assertFalse(response.data["is_overdue"])

    def test_create_task_with_category_priority_and_deadline(self):
        category = self.create_category("Учёба")
        deadline = (timezone.localdate() + timedelta(days=5)).isoformat()

        response = self.create_task(
            title="Повторить тему ORM",
            description="Глава 3",
            category=category["id"],
            priority=3,
            deadline=deadline,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["category"], category["id"])
        self.assertEqual(response.data["priority"], 3)
        self.assertEqual(response.data["deadline"], deadline)
        self.assertFalse(response.data["is_overdue"])

    def test_title_is_required(self):
        for payload in ({"title": ""}, {"title": "   "}, {}):
            response = self.client.post(self.tasks_url, payload, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("title", response.data)

    def test_deadline_in_past_returns_400(self):
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.create_task(title="Просрочка", deadline=yesterday)

        self.assertEqual(response.status_code, 400)
        self.assertIn("deadline", response.data)

    def test_deadline_today_is_accepted(self):
        today = timezone.localdate().isoformat()
        response = self.create_task(title="Сегодня", deadline=today)

        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["is_overdue"])

    def test_foreign_or_unknown_category_returns_400(self):
        foreign_category = self.create_category("Чужая", client=self.other_client, user=self.other_user)

        foreign = self.create_task(category=foreign_category.pk)
        unknown = self.create_task(category=999999)

        self.assertEqual(foreign.status_code, 400)
        self.assertIn("category", foreign.data)
        self.assertEqual(unknown.status_code, 400)

    def test_client_cannot_set_service_fields(self):
        response = self.client.post(
            self.tasks_url,
            {
                "title": "Задача",
                "user": self.other_user.pk,
                "completed_at": "2020-01-01T10:00:00Z",
                "created_at": "2020-01-01T10:00:00Z",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        task = Task.objects.get(pk=response.data["id"])
        self.assertEqual(task.user, self.user)
        self.assertIsNone(task.completed_at)
        self.assertNotEqual(task.created_at.year, 2020)

    def test_done_status_sets_completed_at_and_other_status_clears_it(self):
        task_id = self.create_task().data["id"]
        detail_url = reverse("task-detail", args=[task_id])

        done = self.client.patch(detail_url, {"status": "done"}, format="json")
        self.assertEqual(done.status_code, 200)
        self.assertIsNotNone(done.data["completed_at"])
        first_completed_at = done.data["completed_at"]

        renamed = self.client.patch(detail_url, {"title": "Новое имя"}, format="json")
        self.assertEqual(renamed.data["completed_at"], first_completed_at)

        in_progress = self.client.patch(detail_url, {"status": "in_progress"}, format="json")
        self.assertIsNone(in_progress.data["completed_at"])

    def test_overdue_task_can_be_marked_done(self):
        task = Task.objects.create(
            user=self.user,
            title="Старая задача",
            deadline=timezone.localdate() - timedelta(days=3),
        )
        detail_url = reverse("task-detail", args=[task.pk])

        before = self.client.get(detail_url)
        self.assertTrue(before.data["is_overdue"])

        done = self.client.patch(detail_url, {"status": "done"}, format="json")
        self.assertEqual(done.status_code, 200)
        self.assertFalse(done.data["is_overdue"])
        self.assertIsNotNone(done.data["completed_at"])

    def test_patch_without_deadline_does_not_validate_existing_overdue_deadline(self):
        task = Task.objects.create(
            user=self.user,
            title="Старая задача",
            deadline=timezone.localdate() - timedelta(days=1),
        )
        response = self.client.patch(
            reverse("task-detail", args=[task.pk]),
            {"title": "Переименована"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Переименована")

    def test_patch_deadline_in_past_returns_400_and_null_is_allowed(self):
        task = Task.objects.create(
            user=self.user,
            title="Задача",
            deadline=timezone.localdate() + timedelta(days=1),
        )
        detail_url = reverse("task-detail", args=[task.pk])

        past = self.client.patch(
            detail_url,
            {"deadline": (timezone.localdate() - timedelta(days=1)).isoformat()},
            format="json",
        )
        self.assertEqual(past.status_code, 400)

        cleared = self.client.patch(detail_url, {"deadline": None}, format="json")
        self.assertEqual(cleared.status_code, 200)
        self.assertIsNone(cleared.data["deadline"])

    def test_foreign_task_is_404(self):
        task_id = self.create_task(title="Секрет").data["id"]
        detail_url = reverse("task-detail", args=[task_id])

        self.assertEqual(self.other_client.get(detail_url).status_code, 404)
        self.assertEqual(
            self.other_client.patch(detail_url, {"title": "Взлом"}, format="json").status_code,
            404,
        )
        self.assertEqual(self.other_client.delete(detail_url).status_code, 404)
        self.assertEqual(self.other_client.get(self.tasks_url).data["count"], 0)

    def test_delete_task(self):
        task_id = self.create_task().data["id"]

        response = self.client.delete(reverse("task-detail", args=[task_id]))

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Task.objects.filter(pk=task_id).exists())

    def test_invalid_choice_values_return_400(self):
        bad_status = self.create_task(status="archived")
        bad_priority = self.create_task(priority=10)

        self.assertEqual(bad_status.status_code, 400)
        self.assertEqual(bad_priority.status_code, 400)


class TaskFilterAPITests(BaseTasksAPITest):
    def setUp(self):
        super().setUp()
        self.study = self.create_category("Учёба", user=self.user)
        self.work = self.create_category("Работа", user=self.user)
        today = timezone.localdate()

        self.todo_high = Task.objects.create(
            user=self.user,
            title="Отчёт по практике",
            description="Подготовить презентацию",
            category=self.study,
            status=Task.Status.TODO,
            priority=3,
            deadline=today + timedelta(days=1),
        )
        self.progress_medium = Task.objects.create(
            user=self.user,
            title="Сдать лабораторную",
            description="Отчёт уже написан",
            category=self.study,
            status=Task.Status.IN_PROGRESS,
            priority=2,
            deadline=today - timedelta(days=2),
        )
        self.done_low = Task.objects.create(
            user=self.user,
            title="Купить продукты",
            category=self.work,
            status=Task.Status.DONE,
            priority=1,
            deadline=today - timedelta(days=5),
            completed_at=timezone.now(),
        )
        self.other_task = Task.objects.create(
            user=self.other_user,
            title="Отчёт чужого пользователя",
            status=Task.Status.TODO,
            priority=3,
        )

    def test_filters_by_status_priority_category_and_overdue(self):
        by_status = self.client.get(self.tasks_url, {"status": "todo"}).data
        self.assertEqual(by_status["count"], 1)
        self.assertEqual(by_status["results"][0]["id"], self.todo_high.id)

        by_priority = self.client.get(self.tasks_url, {"priority": 3}).data
        self.assertEqual([item["id"] for item in by_priority["results"]], [self.todo_high.id])

        by_category = self.client.get(self.tasks_url, {"category": self.study.id}).data
        self.assertEqual(by_category["count"], 2)

        overdue = self.client.get(self.tasks_url, {"overdue": "true"}).data
        self.assertEqual([item["id"] for item in overdue["results"]], [self.progress_medium.id])

        not_overdue = self.client.get(self.tasks_url, {"overdue": "false"}).data
        self.assertEqual(
            {item["id"] for item in not_overdue["results"]},
            {self.todo_high.id, self.done_low.id},
        )

    def test_search_matches_title_and_description(self):
        by_title = self.client.get(self.tasks_url, {"search": "лабораторную"}).data
        self.assertEqual([item["id"] for item in by_title["results"]], [self.progress_medium.id])

        by_description = self.client.get(self.tasks_url, {"search": "презентацию"}).data
        self.assertEqual([item["id"] for item in by_description["results"]], [self.todo_high.id])

    def test_ordering_by_priority_deadline_and_created_at(self):
        ascending = self.client.get(self.tasks_url, {"ordering": "priority"}).data
        self.assertEqual(
            [item["priority"] for item in ascending["results"]],
            [1, 2, 3],
        )

        descending = self.client.get(self.tasks_url, {"ordering": "-priority"}).data
        self.assertEqual([item["priority"] for item in descending["results"]], [3, 2, 1])

        by_deadline = self.client.get(self.tasks_url, {"ordering": "deadline"}).data
        self.assertEqual(by_deadline["results"][0]["id"], self.done_low.id)

        by_created = self.client.get(self.tasks_url, {"ordering": "created_at"}).data
        self.assertEqual(by_created["results"][0]["id"], self.todo_high.id)

    def test_filters_search_and_ordering_work_together(self):
        response = self.client.get(
            self.tasks_url,
            {"status": "todo", "search": "Отчёт", "ordering": "-priority"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.todo_high.id)

    def test_invalid_filter_values_return_400(self):
        self.assertEqual(self.client.get(self.tasks_url, {"status": "bad"}).status_code, 400)
        self.assertEqual(self.client.get(self.tasks_url, {"priority": 9}).status_code, 400)
        self.assertEqual(self.client.get(self.tasks_url, {"overdue": "maybe"}).status_code, 400)

    def test_pagination_ten_per_page(self):
        for index in range(10):
            Task.objects.create(user=self.user, title=f"Дополнительная задача {index}")

        first_page = self.client.get(self.tasks_url).data
        second_page = self.client.get(self.tasks_url, {"page": 2}).data

        self.assertEqual(first_page["count"], 13)
        self.assertEqual(len(first_page["results"]), 10)
        self.assertIsNotNone(first_page["next"])
        self.assertIsNone(first_page["previous"])
        self.assertEqual(len(second_page["results"]), 3)
        self.assertIsNotNone(second_page["previous"])


class StatsAPITests(BaseTasksAPITest):
    def setUp(self):
        super().setUp()
        self.summary_url = reverse("stats-summary")
        self.daily_url = reverse("stats-daily")

    def test_stats_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(self.summary_url).status_code, 401)
        self.assertEqual(anonymous.get(self.daily_url).status_code, 401)

    def test_summary_counts_only_own_tasks(self):
        today = timezone.localdate()
        Task.objects.create(user=self.user, title="todo")
        Task.objects.create(
            user=self.user,
            title="in_progress",
            status=Task.Status.IN_PROGRESS,
            deadline=today - timedelta(days=1),
        )
        Task.objects.create(
            user=self.user,
            title="done 1",
            status=Task.Status.DONE,
            deadline=today - timedelta(days=5),
            completed_at=timezone.now(),
        )
        Task.objects.create(
            user=self.user,
            title="done 2",
            status=Task.Status.DONE,
            completed_at=timezone.now(),
        )
        Task.objects.create(user=self.other_user, title="чужое", deadline=today - timedelta(days=1))

        response = self.client.get(self.summary_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            {
                "total": 4,
                "todo": 1,
                "in_progress": 1,
                "done": 2,
                "overdue": 1,
                "completion_rate": 50.0,
            },
        )

    def test_summary_for_user_without_tasks_is_zero(self):
        response = self.client.get(self.summary_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total"], 0)
        self.assertEqual(response.data["completion_rate"], 0)

    def test_deadline_today_is_not_overdue_in_summary(self):
        Task.objects.create(
            user=self.user,
            title="Сегодня",
            deadline=timezone.localdate(),
        )

        response = self.client.get(self.summary_url)

        self.assertEqual(response.data["overdue"], 0)

    def test_daily_returns_all_days_including_zero(self):
        today = timezone.localdate()
        now = timezone.now()
        Task.objects.create(
            user=self.user,
            title="сегодня 1",
            status=Task.Status.DONE,
            completed_at=now,
        )
        Task.objects.create(
            user=self.user,
            title="сегодня 2",
            status=Task.Status.DONE,
            completed_at=now,
        )
        Task.objects.create(
            user=self.user,
            title="вчера",
            status=Task.Status.DONE,
            completed_at=now - timedelta(days=1),
        )
        Task.objects.create(
            user=self.user,
            title="не выполнена",
            status=Task.Status.TODO,
        )
        Task.objects.create(
            user=self.other_user,
            title="чужая выполненная",
            status=Task.Status.DONE,
            completed_at=now,
        )

        response = self.client.get(self.daily_url, {"days": 3})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["days"], 3)
        self.assertEqual(response.data["total_completed"], 3)
        self.assertEqual(
            response.data["results"],
            [
                {"date": (today - timedelta(days=2)).isoformat(), "completed": 0},
                {"date": (today - timedelta(days=1)).isoformat(), "completed": 1},
                {"date": today.isoformat(), "completed": 2},
            ],
        )

    def test_daily_default_is_seven_days(self):
        response = self.client.get(self.daily_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["days"], 7)
        self.assertEqual(len(response.data["results"]), 7)
        self.assertEqual(response.data["results"][-1]["date"], timezone.localdate().isoformat())

    def test_daily_rejects_invalid_days(self):
        for value in ("0", "31", "-1", "abc", "3.5"):
            response = self.client.get(self.daily_url, {"days": value})
            self.assertEqual(response.status_code, 400, msg=f"days={value}")

    def test_daily_accepts_boundary_values(self):
        for value in ("1", "30"):
            response = self.client.get(self.daily_url, {"days": value})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data["results"]), int(value))


class SeedDemoCommandTests(TestCase):
    def test_seed_demo_creates_tasks_and_is_idempotent(self):
        call_command("seed_demo", stdout=io.StringIO())
        call_command("seed_demo", stdout=io.StringIO())

        demo = User.objects.get(username="demo")
        second = User.objects.get(username="second")

        self.assertTrue(demo.check_password("DemoPass!2026"))
        self.assertTrue(second.check_password("SecondPass!2026"))
        self.assertEqual(Category.objects.filter(user=demo).count(), 3)
        self.assertEqual(Task.objects.filter(user=demo).count(), 12)
        self.assertEqual(Task.objects.filter(user=demo, status=Task.Status.TODO).count(), 4)
        self.assertEqual(Task.objects.filter(user=demo, status=Task.Status.IN_PROGRESS).count(), 3)
        self.assertEqual(Task.objects.filter(user=demo, status=Task.Status.DONE).count(), 5)
        self.assertEqual(Task.objects.filter(user=second).count(), 2)
        self.assertTrue(
            Friendship.objects.filter(
                from_user=demo,
                to_user=second,
                status=Friendship.Status.ACCEPTED,
            ).exists()
        )


class ActivityAPITests(BaseTasksAPITest):
    def setUp(self):
        super().setUp()
        self.activity_url = reverse("stats-activity")

    def complete_on(self, days_ago, user=None):
        user = user or self.user
        today = timezone.localdate()
        day = today - timedelta(days=days_ago)
        moment = timezone.make_aware(
            datetime.combine(day, time(12, 0)),
            timezone.get_current_timezone(),
        )
        return Task.objects.create(
            user=user,
            title=f"Выполнено {days_ago} дн. назад",
            status=Task.Status.DONE,
            completed_at=moment,
        )

    def test_activity_requires_authentication(self):
        response = APIClient().get(self.activity_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_activity_default_is_364_days(self):
        response = self.client.get(self.activity_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["days"], 364)
        self.assertEqual(len(response.data["results"]), 364)
        self.assertEqual(
            response.data["results"][-1]["date"], timezone.localdate().isoformat()
        )

    def test_activity_counts_streaks_and_active_days(self):
        self.complete_on(0)
        self.complete_on(0)
        self.complete_on(1)
        self.complete_on(2)
        self.complete_on(4)
        self.complete_on(30)
        self.complete_on(0, user=self.other_user)

        response = self.client.get(self.activity_url, {"days": 7})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_completed"], 5)
        self.assertEqual(response.data["active_days"], 4)
        self.assertEqual(response.data["current_streak"], 3)
        self.assertEqual(response.data["best_streak"], 3)
        self.assertEqual(len(response.data["results"]), 7)

    def test_current_streak_survives_without_today_and_best_keeps_history(self):
        self.complete_on(1)
        self.complete_on(2)
        self.complete_on(10)
        self.complete_on(11)
        self.complete_on(12)

        response = self.client.get(self.activity_url, {"days": 7})

        self.assertEqual(response.data["current_streak"], 2)
        self.assertEqual(response.data["best_streak"], 3)
        self.assertEqual(response.data["total_completed"], 2)

    def test_current_streak_is_zero_when_last_completion_was_long_ago(self):
        self.complete_on(3)
        self.complete_on(4)

        response = self.client.get(self.activity_url, {"days": 7})

        self.assertEqual(response.data["current_streak"], 0)
        self.assertEqual(response.data["best_streak"], 2)

    def test_activity_rejects_invalid_days(self):
        for value in ("0", "366", "-5", "abc", "1.5"):
            response = self.client.get(self.activity_url, {"days": value})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, msg=f"days={value}")

    def test_activity_accepts_boundary_values(self):
        for value in ("1", "365"):
            response = self.client.get(self.activity_url, {"days": value})
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(len(response.data["results"]), int(value))


class LeaderboardAPITests(BaseTasksAPITest):
    def setUp(self):
        super().setUp()
        self.carol = User.objects.create_user(username="carol", password="StrongPass!234")
        self.dave = User.objects.create_user(username="dave", password="StrongPass!234")
        self.leaderboard_url = reverse("leaderboard")

        # Проверяем дружбу в обе стороны: alice → bob и carol → alice.
        Friendship.objects.create(
            from_user=self.user,
            to_user=self.other_user,
            status=Friendship.Status.ACCEPTED,
            accepted_at=timezone.now(),
        )
        Friendship.objects.create(
            from_user=self.carol,
            to_user=self.user,
            status=Friendship.Status.ACCEPTED,
            accepted_at=timezone.now(),
        )
        Friendship.objects.create(
            from_user=self.carol,
            to_user=self.dave,
            status=Friendship.Status.ACCEPTED,
            accepted_at=timezone.now(),
        )

        self.complete_on(0, user=self.user)
        self.complete_on(1, user=self.user)
        self.complete_on(40, user=self.user)
        self.complete_on(0, user=self.other_user)
        self.complete_on(1, user=self.other_user)
        self.complete_on(2, user=self.other_user)
        self.complete_on(5, user=self.carol)
        self.complete_on(20, user=self.carol)
        self.complete_on(35, user=self.carol)
        for days_ago in range(6):
            self.complete_on(days_ago, user=self.dave)

    def complete_on(self, days_ago, user):
        today = timezone.localdate()
        day = today - timedelta(days=days_ago)
        moment = timezone.make_aware(
            datetime.combine(day, time(12, 0)),
            timezone.get_current_timezone(),
        )
        return Task.objects.create(
            user=user,
            title=f"Задача {user.username} {days_ago}",
            status=Task.Status.DONE,
            completed_at=moment,
        )

    def test_leaderboard_requires_authentication(self):
        response = APIClient().get(self.leaderboard_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_completed_counts_tasks_not_days(self):
        for _ in range(3):
            self.complete_on(0, user=self.user)

        response = self.client.get(self.leaderboard_url, {"period": "week"})
        alice = next(item for item in response.data["results"] if item["is_me"])
        self.assertEqual(alice["completed"], 5)
        self.assertEqual(alice["current_streak"], 2)
        self.assertEqual(alice["best_streak"], 2)

        month = self.client.get(self.leaderboard_url, {"period": "month"})
        alice_month = next(item for item in month.data["results"] if item["is_me"])
        self.assertEqual(alice_month["completed"], 5)

    def test_week_leaderboard_includes_only_me_and_accepted_friends(self):
        response = self.client.get(self.leaderboard_url, {"period": "week"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], "week")
        results = response.data["results"]
        self.assertEqual([item["username"] for item in results], ["bob", "alice", "carol"])
        self.assertEqual([item["rank"] for item in results], [1, 2, 3])
        self.assertNotIn("dave", [item["username"] for item in results])

        bob, alice, carol = results
        self.assertEqual(bob["completed"], 3)
        self.assertEqual(alice["completed"], 2)
        self.assertTrue(alice["is_me"])
        self.assertFalse(bob["is_me"])
        self.assertEqual(carol["completed"], 1)
        self.assertEqual(alice["total"], 3)
        self.assertEqual(alice["completion_rate"], 100.0)
        self.assertEqual(alice["current_streak"], 2)
        self.assertEqual(alice["best_streak"], 2)
        self.assertEqual(bob["current_streak"], 3)

    def test_month_and_all_periods_count_history(self):
        month = self.client.get(self.leaderboard_url, {"period": "month"}).data["results"]
        all_time = self.client.get(self.leaderboard_url, {"period": "all"}).data["results"]

        alice_month = next(item for item in month if item["username"] == "alice")
        carol_month = next(item for item in month if item["username"] == "carol")
        self.assertEqual(alice_month["completed"], 2)
        self.assertEqual(carol_month["completed"], 2)

        alice_all = next(item for item in all_time if item["username"] == "alice")
        carol_all = next(item for item in all_time if item["username"] == "carol")
        self.assertEqual(alice_all["completed"], 3)
        self.assertEqual(carol_all["completed"], 3)
        # При равенстве выполненных выше тот, у кого длиннее текущая серия.
        self.assertEqual(
            [item["username"] for item in all_time],
            ["bob", "alice", "carol"],
        )

    def test_default_period_is_week_and_invalid_period_returns_400(self):
        response = self.client.get(self.leaderboard_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["period"], "week")

        invalid = self.client.get(self.leaderboard_url, {"period": "year"})
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("period", invalid.data)

    def test_user_without_friends_sees_only_self(self):
        lonely = User.objects.create_user(username="lonely", password="StrongPass!234")
        token = Token.objects.create(user=lonely)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = client.get(self.leaderboard_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["username"], "lonely")
        self.assertEqual(response.data["results"][0]["rank"], 1)
        self.assertTrue(response.data["results"][0]["is_me"])
