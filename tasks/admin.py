from django.contrib import admin

from .models import Category, Task


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "user", "created_at")
    list_filter = ("user",)
    search_fields = ("name",)
    readonly_fields = ("created_at",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "user",
        "category",
        "status",
        "priority",
        "deadline",
        "completed_at",
        "created_at",
    )
    list_filter = ("status", "priority", "category")
    search_fields = ("title",)
    readonly_fields = ("created_at", "updated_at", "completed_at")
    list_select_related = ("user", "category")
