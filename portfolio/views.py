"""
ポートフォリオビュー。

保有ポジション一覧・損益・資産配分チャートを表示する。
含み損益は現在価格をリアルタイム取得して計算。
"""

import logging
from decimal import Decimal

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.views import View

from portfolio.models import Portfolio, Transaction
from trading.models import Trade, TradeStatus
from services.market_data import get_current_price, DataFetchError
from services.chart_renderer import render_portfolio_pie_chart

logger = logging.getLogger(__name__)


class PortfolioOverviewView(LoginRequiredMixin, View):
    """
    ポートフォリオ概要ビュー。

    保有ポジション・含み損益・実現損益・資産配分円グラフを表示する。
    現在価格の取得に失敗したポジションは取得原価ベースで表示。
    """

    template_name = "portfolio/overview.html"

    def get(self, request) -> render:
        user = request.user
        profile = user.profile

        # 有効なポジション取得
        positions = Portfolio.objects.filter(
            user=user, quantity__gt=Decimal("0")
        ).select_related("asset")

        position_data: list[dict] = []
        total_unrealized = Decimal("0")
        total_market_value = Decimal("0")
        pie_labels: list[str] = []
        pie_values: list[float] = []

        for pos in positions:
            try:
                current_price = get_current_price(pos.asset.symbol)
            except DataFetchError:
                current_price = pos.avg_price

            unrealized = pos.unrealized_pnl(current_price)
            market_value = pos.quantity * current_price
            pnl_pct = (
                (unrealized / pos.total_cost_basis * Decimal("100"))
                if pos.total_cost_basis > 0 else Decimal("0")
            )

            total_unrealized += unrealized
            total_market_value += market_value

            position_data.append({
                "position": pos,
                "current_price": current_price,
                "market_value": market_value,
                "unrealized_pnl": unrealized,
                "pnl_pct": pnl_pct,
            })

            pie_labels.append(pos.asset.symbol)
            pie_values.append(float(market_value))

        # 実現損益
        realized_trades = Trade.objects.filter(
            user=user, status=TradeStatus.CLOSED, pnl__isnull=False
        )
        realized_pnl = sum(
            (t.pnl for t in realized_trades), Decimal("0")
        )

        # クローズ済み取引（直近20件）
        closed_trades = realized_trades.select_related(
            "asset"
        ).order_by("-closed_at")[:20]

        # 総資産
        total_equity = profile.balance + total_market_value

        # 資産配分円グラフ
        pie_chart_html = ""
        if pie_labels:
            # 現金も円グラフに含める
            pie_labels.append("現金")
            pie_values.append(float(profile.balance))
            pie_chart_html = render_portfolio_pie_chart(pie_labels, pie_values)

        return render(request, self.template_name, {
            "profile": profile,
            "positions": position_data,
            "closed_trades": closed_trades,
            "total_equity": total_equity,
            "total_unrealized": total_unrealized,
            "total_market_value": total_market_value,
            "realized_pnl": realized_pnl,
            "pie_chart_html": pie_chart_html,
        })