"""
リスク管理ツールサービス。

ポジションサイズ計算、リスク/リワード比率、最大ドローダウン等の
リスク管理に必要な計算ロジックを提供する。
全計算はDecimalで精密に実行。
"""

import logging
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class RiskCalcError(Exception):
    """リスク計算時の例外。"""
    pass


@dataclass(frozen=True)
class PositionSizeResult:
    """
    ポジションサイズ計算結果。

    Attributes:
        position_size: 推奨ポジションサイズ（株数）
        risk_amount: リスク金額
        total_cost: 想定取引額
        risk_pct_of_capital: 資金に対するリスク比率（%）
    """
    position_size: Decimal
    risk_amount: Decimal
    total_cost: Decimal
    risk_pct_of_capital: Decimal


@dataclass(frozen=True)
class RiskRewardResult:
    """
    リスク/リワード比率計算結果。

    Attributes:
        risk_amount: リスク金額（1株あたり）
        reward_amount: リワード金額（1株あたり）
        risk_reward_ratio: リスク/リワード比率
        breakeven_win_rate: 損益分岐勝率（%）
    """
    risk_amount: Decimal
    reward_amount: Decimal
    risk_reward_ratio: Decimal
    breakeven_win_rate: Decimal


@dataclass(frozen=True)
class DrawdownResult:
    """
    最大ドローダウン計算結果。

    Attributes:
        max_drawdown: 最大ドローダウン額
        max_drawdown_pct: 最大ドローダウン率（%）
        peak_value: ピーク時の値
        trough_value: ボトム時の値
        peak_date: ピーク日
        trough_date: ボトム日
    """
    max_drawdown: float
    max_drawdown_pct: float
    peak_value: float
    trough_value: float
    peak_date: str
    trough_date: str


def calculate_position_size(
    capital: Decimal,
    risk_pct: Decimal,
    entry_price: Decimal,
    stop_loss_price: Decimal,
) -> PositionSizeResult:
    """
    リスクベースのポジションサイズを計算する。

    指定リスク率に基づき、ストップロスまでの距離から
    最適なポジションサイズを算出する。

    Args:
        capital: 総資金
        risk_pct: リスク許容率（%。例: 2.0 = 2%）
        entry_price: エントリー価格
        stop_loss_price: ストップロス価格

    Returns:
        PositionSizeResult

    Raises:
        RiskCalcError: パラメータ不正時
    """
    # バリデーション
    if capital <= Decimal("0"):
        raise RiskCalcError("資金は正の値でなければなりません")
    if risk_pct <= Decimal("0") or risk_pct > Decimal("100"):
        raise RiskCalcError("リスク率は0〜100%の範囲で指定してください")
    if entry_price <= Decimal("0"):
        raise RiskCalcError("エントリー価格は正の値でなければなりません")
    if stop_loss_price <= Decimal("0"):
        raise RiskCalcError("ストップロス価格は正の値でなければなりません")

    # リスク金額 = 資金 × リスク率
    risk_amount = capital * (risk_pct / Decimal("100"))

    # 1株あたりのリスク = |エントリー価格 - ストップロス価格|
    per_share_risk = abs(entry_price - stop_loss_price)
    if per_share_risk == Decimal("0"):
        raise RiskCalcError(
            "エントリー価格とストップロス価格が同一です"
        )

    # ポジションサイズ = リスク金額 ÷ 1株あたりのリスク
    position_size = (risk_amount / per_share_risk).quantize(Decimal("1"))
    total_cost = position_size * entry_price

    # 資金を超過する場合は調整
    if total_cost > capital:
        position_size = (capital / entry_price).quantize(Decimal("1"))
        total_cost = position_size * entry_price

    actual_risk_pct = (
        (per_share_risk * position_size) / capital * Decimal("100")
    ).quantize(Decimal("0.01"))

    logger.debug(
        "ポジションサイズ計算: capital=%s, risk=%s%%, size=%s",
        capital, risk_pct, position_size,
    )

    return PositionSizeResult(
        position_size=position_size,
        risk_amount=risk_amount.quantize(Decimal("0.01")),
        total_cost=total_cost.quantize(Decimal("0.01")),
        risk_pct_of_capital=actual_risk_pct,
    )


def calculate_risk_reward(
    entry_price: Decimal,
    stop_loss_price: Decimal,
    take_profit_price: Decimal,
) -> RiskRewardResult:
    """
    リスク/リワード比率を計算する。

    Args:
        entry_price: エントリー価格
        stop_loss_price: ストップロス価格
        take_profit_price: テイクプロフィット価格

    Returns:
        RiskRewardResult

    Raises:
        RiskCalcError: パラメータ不正時
    """
    for name, val in [
        ("エントリー", entry_price),
        ("ストップロス", stop_loss_price),
        ("テイクプロフィット", take_profit_price),
    ]:
        if val <= Decimal("0"):
            raise RiskCalcError(f"{name}価格は正の値でなければなりません")

    risk = abs(entry_price - stop_loss_price)
    reward = abs(take_profit_price - entry_price)

    if risk == Decimal("0"):
        raise RiskCalcError("リスク（エントリーとSLの差）がゼロです")
    if reward == Decimal("0"):
        raise RiskCalcError("リワード（エントリーとTPの差）がゼロです")

    ratio = (reward / risk).quantize(Decimal("0.01"))

    # 損益分岐勝率 = 1 / (1 + R/R比率) × 100
    breakeven = (
        Decimal("1") / (Decimal("1") + ratio) * Decimal("100")
    ).quantize(Decimal("0.01"))

    return RiskRewardResult(
        risk_amount=risk.quantize(Decimal("0.01")),
        reward_amount=reward.quantize(Decimal("0.01")),
        risk_reward_ratio=ratio,
        breakeven_win_rate=breakeven,
    )


def calculate_risk_per_trade(
    capital: Decimal,
    risk_pct: Decimal,
    num_positions: int = 1,
) -> dict[str, Decimal]:
    """
    1取引あたりのリスク金額を計算する。

    Args:
        capital: 総資金
        risk_pct: 1取引あたりのリスク率（%）
        num_positions: 同時保有ポジション数

    Returns:
        リスク計算結果辞書
    """
    if capital <= Decimal("0"):
        raise RiskCalcError("資金は正の値でなければなりません")
    if num_positions < 1:
        raise RiskCalcError("ポジション数は1以上でなければなりません")

    risk_per_trade = capital * (risk_pct / Decimal("100"))
    total_risk = risk_per_trade * num_positions
    total_risk_pct = (total_risk / capital * Decimal("100")).quantize(Decimal("0.01"))

    return {
        "capital": capital,
        "risk_pct": risk_pct,
        "risk_per_trade": risk_per_trade.quantize(Decimal("0.01")),
        "num_positions": Decimal(str(num_positions)),
        "total_risk": total_risk.quantize(Decimal("0.01")),
        "total_risk_pct": total_risk_pct,
        "remaining_capital": (capital - total_risk).quantize(Decimal("0.01")),
    }


def calculate_max_drawdown(
    equity_series: pd.Series,
) -> DrawdownResult:
    """
    最大ドローダウンを計算する。

    Args:
        equity_series: エクイティ値の時系列（DatetimeIndex推奨）

    Returns:
        DrawdownResult

    Raises:
        RiskCalcError: データ不足時
    """
    if len(equity_series) < 2:
        raise RiskCalcError("ドローダウン計算には最低2データポイントが必要です")

    values = equity_series.values.astype(float)

    # 累積最大値（ランニングピーク）
    cummax = np.maximum.accumulate(values)
    # ドローダウン額
    drawdowns = cummax - values
    # ドローダウン率
    drawdown_pct = np.where(cummax > 0, drawdowns / cummax * 100, 0)

    # 最大ドローダウンのインデックス
    max_dd_idx = np.argmax(drawdown_pct)
    # 対応するピークのインデックス
    peak_idx = np.argmax(values[:max_dd_idx + 1]) if max_dd_idx > 0 else 0

    # 日付の取得
    if hasattr(equity_series.index, "strftime"):
        peak_date = str(equity_series.index[peak_idx])
        trough_date = str(equity_series.index[max_dd_idx])
    else:
        peak_date = str(peak_idx)
        trough_date = str(max_dd_idx)

    return DrawdownResult(
        max_drawdown=float(drawdowns[max_dd_idx]),
        max_drawdown_pct=float(drawdown_pct[max_dd_idx]),
        peak_value=float(values[peak_idx]),
        trough_value=float(values[max_dd_idx]),
        peak_date=peak_date,
        trough_date=trough_date,
    )