"""ポートフォリオ・トランザクション管理画面設定。"""

from django.contrib import admin
from portfolio.models import Portfolio, Transaction


@admin.register(Portfolio)
class PortfolioAdmin(admin.ModelAdmin):
    """Portfolio管理画面。"""

    list_display = ("user", "asset", "quantity", "avg_price", "updated_at")
    search_fields = ("user__username", "asset__symbol")
    list_filter = ("asset__asset_type",)
    ordering = ("user__username", "asset__symbol")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    """Transaction管理画面。種別フィルタ・日付階層を提供。"""

    list_display = (
        "id", "user", "transaction_type", "amount",
        "balance_after", "description", "created_at",
    )
    search_fields = ("user__username", "description")
    list_filter = ("transaction_type", "created_at")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)
    date_hierarchy = "created_at"