"""
テクニカル分析・リスク管理ビュー。

指標選択画面とリスク計算ツール画面を提供する。
計算ロジックはservices層に完全委譲。
"""

import logging
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render, redirect
from django.views import View

from services.market_data import (
    get_ohlc_data,
    get_ticker_info,
    VALID_TIMEFRAMES,
    MarketDataError,
)
from services.indicators import (
    apply_indicators,
    INDICATOR_LABELS,
    IndicatorError,
)
from services.chart_renderer import render_candlestick_chart
from services.risk_tools import (
    calculate_position_size,
    calculate_risk_reward,
    calculate_risk_per_trade,
    RiskCalcError,
)

logger = logging.getLogger(__name__)


class IndicatorAnalysisView(LoginRequiredMixin, View):
    """
    テクニカル分析ビュー。

    シンボル・タイムフレーム・複数指標を選択し、
    指標付きチャートを表示する。
    """

    template_name = "analysis/indicators.html"

    def get(self, request) -> render:
        symbol = request.GET.get("symbol", "").upper()
        timeframe = request.GET.get("timeframe", "3M")
        selected = request.GET.getlist("indicators")

        ctx: dict = {
            "symbol": symbol,
            "timeframe": timeframe,
            "timeframes": VALID_TIMEFRAMES,
            "available_indicators": INDICATOR_LABELS,
            "selected_indicators": selected,
            "chart_html": "",
            "summary": None,
        }

        if not symbol:
            return render(request, self.template_name, ctx)

        # バリデーション
        if timeframe not in VALID_TIMEFRAMES:
            timeframe = "3M"

        try:
            ctx["summary"] = get_ticker_info(symbol)
            df = get_ohlc_data(symbol, timeframe)
        except MarketDataError as e:
            messages.error(request, str(e))
            return render(request, self.template_name, ctx)

        # 指標適用
        if selected:
            try:
                df = apply_indicators(df, selected)
            except IndicatorError as e:
                messages.warning(request, f"指標計算エラー: {e}")

        # チャート描画
        try:
            ctx["chart_html"] = render_candlestick_chart(
                df, symbol, indicators=selected
            )
        except Exception as e:
            logger.error("チャート描画エラー: %s", str(e))
            messages.error(request, "チャート描画に失敗しました")

        return render(request, self.template_name, ctx)


class RiskCalculatorView(LoginRequiredMixin, View):
    """
    リスク管理ツールビュー。

    ポジションサイズ計算・R/R比率計算・リスク額計算の
    3ツールを1ページに統合して提供する。
    """

    template_name = "analysis/risk_calculator.html"

    def get(self, request) -> render:
        return render(request, self.template_name, {
            "balance": request.user.profile.balance,
        })

    def post(self, request) -> render:
        calc_type = request.POST.get("calc_type", "")
        ctx: dict = {"balance": request.user.profile.balance}

        try:
            if calc_type == "position_size":
                ctx["ps_result"] = self._calc_position_size(request)
            elif calc_type == "risk_reward":
                ctx["rr_result"] = self._calc_risk_reward(request)
            elif calc_type == "risk_per_trade":
                ctx["rpt_result"] = self._calc_risk_per_trade(request)
            else:
                messages.error(request, "不明な計算種別です")
        except (RiskCalcError, InvalidOperation, ValueError) as e:
            messages.error(request, str(e))

        return render(request, self.template_name, ctx)

    def _calc_position_size(self, request) -> object:
        """ポジションサイズ計算の入力抽出と実行。"""
        capital = Decimal(request.POST.get("ps_capital", "0"))
        risk_pct = Decimal(request.POST.get("ps_risk_pct", "2"))
        entry = Decimal(request.POST.get("ps_entry", "0"))
        sl = Decimal(request.POST.get("ps_stop_loss", "0"))
        return calculate_position_size(capital, risk_pct, entry, sl)

    def _calc_risk_reward(self, request) -> object:
        """R/R比率計算の入力抽出と実行。"""
        entry = Decimal(request.POST.get("rr_entry", "0"))
        sl = Decimal(request.POST.get("rr_stop_loss", "0"))
        tp = Decimal(request.POST.get("rr_take_profit", "0"))
        return calculate_risk_reward(entry, sl, tp)

    def _calc_risk_per_trade(self, request) -> dict:
        """リスク額計算の入力抽出と実行。"""
        capital = Decimal(request.POST.get("rpt_capital", "0"))
        risk_pct = Decimal(request.POST.get("rpt_risk_pct", "2"))
        positions = int(request.POST.get("rpt_positions", "1"))
        return calculate_risk_per_trade(capital, risk_pct, positions)