"""
取引ビュー。

注文作成・取引決済画面を提供する。
注文実行ロジックはtradng_engineサービスに完全委譲。
"""

import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from trading.forms import TradeForm
from trading.models import Trade, TradeStatus
from services.trading_engine import (
    OrderRequest,
    execute_order,
    close_trade,
    TradingError,
)
from services.market_data import get_ticker_info, MarketDataError

logger = logging.getLogger(__name__)


class TradeCreateView(LoginRequiredMixin, View):
    """
    注文作成ビュー。

    GETで注文フォーム表示（シンボルプリセット対応）、
    POSTで注文実行をtradng_engineに委譲する。
    """

    template_name = "trading/trade_form.html"

    def get(self, request) -> render:
        symbol = request.GET.get("symbol", "").upper()
        initial: dict = {}
        summary = None

        if symbol:
            initial["symbol"] = symbol
            try:
                summary = get_ticker_info(symbol)
            except MarketDataError:
                pass

        form = TradeForm(initial=initial)
        return render(request, self.template_name, {
            "form": form,
            "summary": summary,
            "balance": request.user.profile.balance,
        })

    def post(self, request) -> redirect:
        form = TradeForm(request.POST)

        if not form.is_valid():
            return render(request, self.template_name, {
                "form": form,
                "balance": request.user.profile.balance,
            })

        cd = form.cleaned_data
        order = OrderRequest(
            user_id=request.user.id,
            symbol=cd["symbol"],
            order_type=cd["order_type"],
            quantity=cd["quantity"],
            stop_loss=cd.get("stop_loss"),
            take_profit=cd.get("take_profit"),
        )

        try:
            result = execute_order(order)
            messages.success(request, result.message)
            return redirect("portfolio:overview")
        except TradingError as e:
            messages.error(request, str(e))
            return render(request, self.template_name, {
                "form": form,
                "balance": request.user.profile.balance,
            })


class TradeCloseView(LoginRequiredMixin, View):
    """
    取引決済ビュー。

    POSTのみ受付。指定取引IDを現在価格で決済する。
    """

    def post(self, request, trade_id: int):
        try:
            result = close_trade(trade_id, request.user.id)
            messages.success(request, result.message)
        except TradingError as e:
            messages.error(request, str(e))
        return redirect("portfolio:overview")


class TradeHistoryView(LoginRequiredMixin, View):
    """取引履歴ビュー。全取引をステータス別にフィルタ可能。"""

    template_name = "trading/history.html"

    def get(self, request) -> render:
        status_filter = request.GET.get("status", "")
        trades = Trade.objects.filter(
            user=request.user
        ).select_related("asset").order_by("-created_at")

        if status_filter and status_filter in dict(TradeStatus.choices):
            trades = trades.filter(status=status_filter)

        return render(request, self.template_name, {
            "trades": trades[:100],
            "status_filter": status_filter,
            "status_choices": TradeStatus.choices,
        })