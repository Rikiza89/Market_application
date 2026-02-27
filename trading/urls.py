"""取引URLルーティング。"""

from django.urls import path
from trading.views import TradeCreateView, TradeCloseView, TradeHistoryView

app_name = "trading"

urlpatterns: list = [
    path("new/", TradeCreateView.as_view(), name="create"),
    path("close/<int:trade_id>/", TradeCloseView.as_view(), name="close"),
    path("history/", TradeHistoryView.as_view(), name="history"),
]