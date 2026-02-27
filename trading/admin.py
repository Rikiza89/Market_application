"""取引管理画面設定。"""

from django.contrib import admin
from trading.models import Trade


@admin.register(Trade)
class TradeAdmin(admin.ModelAdmin):
    """Trade管理画面。ステータスフィルタ・ユーザー検索を提供。"""

    list_display = (
        "id", "user", "asset", "order_type", "quantity",
        "price", "status", "pnl", "created_at", "closed_at",
    )
    search_fields = ("user__username", "asset__symbol")
    list_filter = ("status", "order_type", "asset__asset_type", "created_at")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)
    date_hierarchy = "created_at"