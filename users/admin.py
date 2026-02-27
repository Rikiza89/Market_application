"""ユーザープロファイル管理画面設定。"""

from django.contrib import admin
from users.models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    """UserProfile管理画面。残高の検索・フィルタリングを提供。"""

    list_display = ("user", "balance", "created_at", "updated_at")
    search_fields = ("user__username", "user__email")
    list_filter = ("created_at",)
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)