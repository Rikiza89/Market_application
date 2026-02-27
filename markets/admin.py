"""市場資産管理画面設定。"""

from django.contrib import admin
from markets.models import Asset


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    """Asset管理画面。シンボル検索・種別フィルタを提供。"""

    list_display = ("symbol", "name", "asset_type", "exchange", "is_active", "created_at")
    search_fields = ("symbol", "name")
    list_filter = ("asset_type", "is_active", "exchange")
    ordering = ("symbol",)