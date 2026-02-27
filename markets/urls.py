"""市場データURLルーティング。"""

from django.urls import path
from markets.views import MarketSearchView, MarketDetailView

app_name = "markets"

urlpatterns: list = [
    path("", MarketSearchView.as_view(), name="search"),
    path("<str:symbol>/", MarketDetailView.as_view(), name="detail"),
]