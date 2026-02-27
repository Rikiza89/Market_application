"""
市場データビュー。

シンボル検索・銘柄詳細チャート画面を提供する。
データ取得・指標計算・チャート描画は全てサービス層に委譲。
"""

import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.views import View

from services.market_data import (
    get_ticker_info,
    get_ohlc_data,
    search_symbols,
    VALID_TIMEFRAMES,
    MarketDataError,
)
from services.indicators import (
    apply_indicators,
    IndicatorType,
    INDICATOR_LABELS,
    IndicatorError,
)
from services.chart_renderer import render_candlestick_chart, render_line_chart

logger = logging.getLogger(__name__)


class MarketSearchView(LoginRequiredMixin, View):
    """
    銘柄検索ビュー。

    GETで検索フォーム表示、クエリパラメータ付きGETで検索実行。
    """

    template_name = "market/search.html"

    def get(self, request) -> render:
        query = request.GET.get("q", "").strip()
        results: list[dict] = []

        if query:
            results = search_symbols(query, max_results=15)
            if not results:
                messages.info(request, f"'{query}' に一致する銘柄が見つかりませんでした")

        return render(request, self.template_name, {
            "query": query,
            "results": results,
        })


class MarketDetailView(LoginRequiredMixin, View):
    """
    銘柄詳細ビュー。

    指定シンボルの価格情報・チャート・テクニカル指標を表示する。
    タイムフレーム・指標はクエリパラメータで指定。
    """

    template_name = "market/detail.html"

    def get(self, request, symbol: str) -> render:
        symbol = symbol.upper()
        timeframe = request.GET.get("timeframe", "3M")
        chart_type = request.GET.get("chart_type", "candlestick")
        selected_indicators = request.GET.getlist("indicators")

        # タイムフレームバリデーション
        if timeframe not in VALID_TIMEFRAMES:
            timeframe = "3M"

        ctx: dict = {
            "symbol": symbol,
            "timeframe": timeframe,
            "chart_type": chart_type,
            "timeframes": VALID_TIMEFRAMES,
            "available_indicators": INDICATOR_LABELS,
            "selected_indicators": selected_indicators,
            "summary": None,
            "chart_html": "",
        }

        # 市場サマリー取得
        try:
            ctx["summary"] = get_ticker_info(symbol)
        except MarketDataError as e:
            messages.error(request, f"銘柄情報の取得に失敗しました: {e}")
            return render(request, self.template_name, ctx)

        # OHLCデータ取得
        try:
            df = get_ohlc_data(symbol, timeframe)
        except MarketDataError as e:
            messages.error(request, f"チャートデータの取得に失敗しました: {e}")
            return render(request, self.template_name, ctx)

        # テクニカル指標の適用
        if selected_indicators:
            try:
                df = apply_indicators(df, selected_indicators)
            except IndicatorError as e:
                messages.warning(request, f"一部の指標計算に失敗しました: {e}")

        # チャート描画
        try:
            if chart_type == "line":
                ctx["chart_html"] = render_line_chart(df, symbol)
            else:
                ctx["chart_html"] = render_candlestick_chart(
                    df, symbol, indicators=selected_indicators
                )
        except Exception as e:
            logger.error("チャート描画エラー: %s", str(e))
            messages.error(request, "チャートの描画に失敗しました")

        return render(request, self.template_name, ctx)