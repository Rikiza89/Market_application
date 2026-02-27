"""バックテストURLルーティング。"""

from django.urls import path
from strategy_backtesting.views import BacktestRunView

app_name = "backtesting"

urlpatterns: list = [
    path("", BacktestRunView.as_view(), name="run"),
]