"""ポートフォリオURLルーティング。"""

from django.urls import path
from portfolio.views import PortfolioOverviewView

app_name = "portfolio"

urlpatterns: list = [
    path("", PortfolioOverviewView.as_view(), name="overview"),
]