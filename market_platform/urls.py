"""
ルートURLルーティング設定。

各アプリのURLを名前空間付きでインクルードする。
ダッシュボードをルートURLに配置。
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns: list = [
    path("admin/", admin.site.urls),
    # ルートURLはダッシュボードへリダイレクト
    path("", RedirectView.as_view(url="/users/", permanent=False)),
    path("users/", include("users.urls", namespace="users")),
    path("markets/", include("markets.urls", namespace="markets")),
    path("trading/", include("trading.urls", namespace="trading")),
    path("portfolio/", include("portfolio.urls", namespace="portfolio")),
    path("analysis/", include("analysis.urls", namespace="analysis")),
    path("backtesting/", include("strategy_backtesting.urls", namespace="backtesting")),
]

# 開発環境でのメディアファイル配信
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)