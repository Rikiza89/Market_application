"""
バックテストビュー。

戦略選択・バックテスト実行・結果表示画面を提供する。
バックテスト実行はbacktest_engineサービスに委譲。
"""

import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.views import View

from strategy_backtesting.forms import BacktestForm
from services.backtest_engine import (
    run_backtest,
    BacktestError,
    STRATEGY_LABELS,
)
from services.chart_renderer import render_equity_curve

logger = logging.getLogger(__name__)


class BacktestRunView(LoginRequiredMixin, View):
    """
    バックテスト実行ビュー。

    GETでフォーム表示、POSTでバックテスト実行し結果画面へ遷移。
    """

    template_name = "backtesting/run.html"
    result_template = "backtesting/result.html"

    def get(self, request) -> render:
        return render(request, self.template_name, {
            "form": BacktestForm(),
        })

    def post(self, request) -> render:
        form = BacktestForm(request.POST)

        if not form.is_valid():
            return render(request, self.template_name, {"form": form})

        cd = form.cleaned_data

        try:
            result = run_backtest(
                symbol=cd["symbol"].upper(),
                strategy_name=cd["strategy"],
                start_date=str(cd["start_date"]) if cd.get("start_date") else None,
                end_date=str(cd["end_date"]) if cd.get("end_date") else None,
                initial_capital=cd["initial_capital"],
            )
        except BacktestError as e:
            messages.error(request, str(e))
            return render(request, self.template_name, {"form": form})

        # エクイティカーブチャート生成
        equity_chart_html = ""
        if result.equity_curve:
            dates = [ec["date"] for ec in result.equity_curve]
            equity = [ec["equity"] for ec in result.equity_curve]
            equity_chart_html = render_equity_curve(dates, equity)

        # 戦略表示名の取得
        strategy_label = STRATEGY_LABELS.get(cd["strategy"], cd["strategy"])

        return render(request, self.result_template, {
            "result": result,
            "strategy_label": strategy_label,
            "equity_chart_html": equity_chart_html,
            "form": form,
        })