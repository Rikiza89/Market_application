"""テクニカル分析URLルーティング。"""

from django.urls import path
from analysis.views import IndicatorAnalysisView, RiskCalculatorView

app_name = "analysis"

urlpatterns: list = [
    path("", IndicatorAnalysisView.as_view(), name="indicators"),
    path("risk/", RiskCalculatorView.as_view(), name="risk_calculator"),
]