"""
チャート描画サービス。

PlotlyでインタラクティブなHTMLチャートを生成する。
全チャートはHTMLフラグメント（div+script）として返され、
テンプレートにそのまま埋め込み可能。ディスクI/Oは発生しない。
"""

import logging
from typing import Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from services.indicators import OVERLAY_INDICATORS

logger = logging.getLogger(__name__)

# デフォルトのチャートレイアウト設定
_DEFAULT_LAYOUT: dict = {
    "template": "plotly_dark",
    "paper_bgcolor": "#1e1e2f",
    "plot_bgcolor": "#1e1e2f",
    "font": {"color": "#e0e0e0", "family": "sans-serif"},
    "margin": {"l": 50, "r": 30, "t": 50, "b": 40},
    "xaxis_rangeslider_visible": False,
    "height": 500,
    "legend": {
        "orientation": "h",
        "yanchor": "bottom",
        "y": 1.02,
        "xanchor": "right",
        "x": 1,
    },
}

# 指標の描画色定義
_INDICATOR_COLORS: dict[str, str] = {
    "sma": "#FF6B6B",
    "ema": "#4ECDC4",
    "bb_upper": "#95E1D3",
    "bb_middle": "#F38181",
    "bb_lower": "#95E1D3",
    "vwap": "#FCE38A",
    "rsi": "#AA96DA",
    "macd": "#6C5CE7",
    "macd_signal": "#FD79A8",
    "macd_histogram": "#00CEC9",
    "atr": "#E17055",
}


def render_candlestick_chart(
    df: pd.DataFrame,
    symbol: str,
    indicators: Optional[list[str]] = None,
) -> str:
    """
    ローソク足チャートをPlotly HTMLとして生成する。

    オーバーレイ指標は価格チャート上に、
    非オーバーレイ指標（RSI, MACD, ATR）は別パネルに表示する。

    Args:
        df: OHLCVデータ（指標カラム付きの場合あり）
        symbol: 表示用シンボル名
        indicators: 適用済み指標名リスト（カラム名の自動検出に使用）

    Returns:
        PlotlyチャートのHTMLフラグメント文字列
    """
    if indicators is None:
        indicators = []

    # 非オーバーレイ指標の有無でサブプロット構成を決定
    has_volume = "volume" in df.columns and df["volume"].sum() > 0
    separate_indicators = _detect_separate_indicators(df, indicators)
    num_panels = 1 + (1 if has_volume else 0) + len(separate_indicators)

    # パネルの高さ比率を計算
    row_heights = [0.5]
    if has_volume:
        row_heights.append(0.15)
    for _ in separate_indicators:
        row_heights.append(0.35 / max(len(separate_indicators), 1))

    fig = make_subplots(
        rows=num_panels,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=row_heights,
    )

    # --- ローソク足 ---
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name=symbol,
            increasing_line_color="#26A69A",
            decreasing_line_color="#EF5350",
        ),
        row=1, col=1,
    )

    # --- オーバーレイ指標 ---
    _add_overlay_indicators(fig, df, row=1)

    # --- 出来高 ---
    current_row = 2
    if has_volume:
        # 陽線・陰線で色分け
        colors = [
            "#26A69A" if c >= o else "#EF5350"
            for c, o in zip(df["close"], df["open"])
        ]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df["volume"],
                name="出来高",
                marker_color=colors,
                opacity=0.7,
            ),
            row=current_row, col=1,
        )
        current_row += 1

    # --- 非オーバーレイ指標 ---
    for indicator_name in separate_indicators:
        _add_separate_indicator(fig, df, indicator_name, row=current_row)
        current_row += 1

    # --- レイアウト ---
    total_height = 500 + (num_panels - 1) * 150
    fig.update_layout(
        **_DEFAULT_LAYOUT,
        title=f"{symbol} チャート",
        height=total_height,
    )

    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def render_line_chart(
    df: pd.DataFrame,
    symbol: str,
    column: str = "close",
) -> str:
    """
    シンプルなラインチャートを生成する。

    Args:
        df: データ（DatetimeIndex）
        symbol: 表示用シンボル名
        column: 描画対象カラム名

    Returns:
        PlotlyチャートのHTMLフラグメント
    """
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=df[column],
            mode="lines",
            name=symbol,
            line={"color": "#4ECDC4", "width": 2},
        )
    )
    fig.update_layout(
        **_DEFAULT_LAYOUT,
        title=f"{symbol} 終値",
    )
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def render_portfolio_pie_chart(
    labels: list[str],
    values: list[float],
    title: str = "資産配分",
) -> str:
    """
    ポートフォリオの円グラフを生成する。

    Args:
        labels: 資産名リスト
        values: 保有額リスト
        title: チャートタイトル

    Returns:
        PlotlyチャートのHTMLフラグメント
    """
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.4,
                textinfo="label+percent",
                marker={"colors": [
                    "#4ECDC4", "#FF6B6B", "#FCE38A", "#AA96DA",
                    "#6C5CE7", "#FD79A8", "#00CEC9", "#E17055",
                ]},
            )
        ]
    )
    fig.update_layout(
        **_DEFAULT_LAYOUT,
        title=title,
        height=400,
    )
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def render_equity_curve(
    dates: list,
    equity: list[float],
    title: str = "エクイティカーブ",
) -> str:
    """
    バックテスト結果のエクイティカーブを描画する。

    Args:
        dates: 日付リスト
        equity: エクイティ値リスト
        title: チャートタイトル

    Returns:
        PlotlyチャートのHTMLフラグメント
    """
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=equity,
            mode="lines",
            name="エクイティ",
            line={"color": "#4ECDC4", "width": 2},
            fill="tozeroy",
            fillcolor="rgba(78, 205, 196, 0.1)",
        )
    )
    fig.update_layout(
        **_DEFAULT_LAYOUT,
        title=title,
        yaxis_title="エクイティ (¥)",
    )
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


def _detect_separate_indicators(
    df: pd.DataFrame,
    indicators: list[str],
) -> list[str]:
    """
    DataFrameから非オーバーレイ指標を検出する。

    Args:
        df: 指標付きDataFrame
        indicators: 指定された指標名リスト

    Returns:
        別パネルに表示すべき指標名リスト
    """
    separate: list[str] = []
    for ind in indicators:
        if ind not in OVERLAY_INDICATORS:
            # DataFrameに対応カラムが存在するか確認
            if ind == "macd" and "macd" in df.columns:
                separate.append("macd")
            elif ind == "rsi" and "rsi" in df.columns:
                separate.append("rsi")
            elif ind == "atr" and "atr" in df.columns:
                separate.append("atr")
    return separate


def _add_overlay_indicators(
    fig: go.Figure,
    df: pd.DataFrame,
    row: int,
) -> None:
    """
    オーバーレイ指標を価格チャートに追加する。

    SMA/EMA/ボリンジャーバンド/VWAPを自動検出して描画。
    """
    for col in df.columns:
        color = None
        name = col

        if col.startswith("sma_"):
            color = _INDICATOR_COLORS["sma"]
            name = f"SMA({col.split('_')[1]})"
        elif col.startswith("ema_"):
            color = _INDICATOR_COLORS["ema"]
            name = f"EMA({col.split('_')[1]})"
        elif col == "bb_upper":
            color = _INDICATOR_COLORS["bb_upper"]
            name = "BB上限"
        elif col == "bb_lower":
            color = _INDICATOR_COLORS["bb_lower"]
            name = "BB下限"
        elif col == "bb_middle":
            color = _INDICATOR_COLORS["bb_middle"]
            name = "BB中間"
        elif col == "vwap":
            color = _INDICATOR_COLORS["vwap"]
            name = "VWAP"

        if color:
            # ボリンジャーバンドの上下は破線で表示
            dash = "dash" if col in ("bb_upper", "bb_lower") else "solid"
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=df[col],
                    mode="lines",
                    name=name,
                    line={"color": color, "width": 1.5, "dash": dash},
                ),
                row=row, col=1,
            )


def _add_separate_indicator(
    fig: go.Figure,
    df: pd.DataFrame,
    indicator_name: str,
    row: int,
) -> None:
    """
    非オーバーレイ指標を別パネルに追加する。

    RSI, MACD, ATRをそれぞれ適切な形式で描画。
    RSIには買われ過ぎ/売られ過ぎラインを追加。
    """
    if indicator_name == "rsi" and "rsi" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df["rsi"],
                name="RSI", mode="lines",
                line={"color": _INDICATOR_COLORS["rsi"], "width": 1.5},
            ),
            row=row, col=1,
        )
        # 買われ過ぎ(70)/売られ過ぎ(30)ライン
        for level, color in [(70, "#EF5350"), (30, "#26A69A")]:
            fig.add_hline(
                y=level, line_dash="dash", line_color=color,
                opacity=0.5, row=row, col=1,
            )

    elif indicator_name == "macd":
        if "macd" in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index, y=df["macd"],
                    name="MACD", mode="lines",
                    line={"color": _INDICATOR_COLORS["macd"], "width": 1.5},
                ),
                row=row, col=1,
            )
        if "macd_signal" in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index, y=df["macd_signal"],
                    name="シグナル", mode="lines",
                    line={"color": _INDICATOR_COLORS["macd_signal"], "width": 1.5},
                ),
                row=row, col=1,
            )
        if "macd_histogram" in df.columns:
            # ヒストグラムは正負で色分け
            colors = [
                "#26A69A" if v >= 0 else "#EF5350"
                for v in df["macd_histogram"].fillna(0)
            ]
            fig.add_trace(
                go.Bar(
                    x=df.index, y=df["macd_histogram"],
                    name="ヒストグラム", marker_color=colors, opacity=0.6,
                ),
                row=row, col=1,
            )

    elif indicator_name == "atr" and "atr" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df["atr"],
                name="ATR", mode="lines",
                line={"color": _INDICATOR_COLORS["atr"], "width": 1.5},
            ),
            row=row, col=1,
        )