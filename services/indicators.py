"""
テクニカル指標計算サービス。

pandas-taを使用してOHLCデータにテクニカル指標を付加する。
各指標は独立した関数として定義し、組み合わせ可能な設計。
入力DataFrameは変更せず、新しいカラムを追加したコピーを返す。
"""

import logging
from enum import Enum
from typing import Optional

import pandas as pd
import pandas_ta as ta

logger = logging.getLogger(__name__)


class IndicatorType(str, Enum):
    """利用可能なテクニカル指標の列挙型。"""

    SMA = "sma"
    EMA = "ema"
    RSI = "rsi"
    MACD = "macd"
    BOLLINGER = "bbands"
    ATR = "atr"
    VWAP = "vwap"


# 指標のUI表示名マッピング
INDICATOR_LABELS: dict[str, str] = {
    IndicatorType.SMA: "単純移動平均 (SMA)",
    IndicatorType.EMA: "指数移動平均 (EMA)",
    IndicatorType.RSI: "RSI",
    IndicatorType.MACD: "MACD",
    IndicatorType.BOLLINGER: "ボリンジャーバンド",
    IndicatorType.ATR: "ATR",
    IndicatorType.VWAP: "VWAP",
}

# 指標がオーバーレイ（価格チャート上に表示）か別パネルか
OVERLAY_INDICATORS: set[str] = {
    IndicatorType.SMA,
    IndicatorType.EMA,
    IndicatorType.BOLLINGER,
    IndicatorType.VWAP,
}


class IndicatorError(Exception):
    """指標計算時の例外。"""
    pass


def _validate_ohlc(df: pd.DataFrame) -> None:
    """
    OHLCデータの妥当性を検証する。

    Args:
        df: 検証対象DataFrame

    Raises:
        IndicatorError: 必須カラム不足またはデータ不足
    """
    required = {"open", "high", "low", "close"}
    missing = required - set(df.columns)
    if missing:
        raise IndicatorError(f"必須カラム不足: {missing}")
    if len(df) < 2:
        raise IndicatorError("指標計算には最低2行のデータが必要です")


def apply_sma(
    df: pd.DataFrame,
    period: int = 20,
) -> pd.DataFrame:
    """
    単純移動平均を計算し追加する。

    Args:
        df: OHLCデータ
        period: 移動平均期間

    Returns:
        SMAカラムが追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    col_name = f"sma_{period}"
    result[col_name] = ta.sma(result["close"], length=period)
    logger.debug("SMA計算完了: period=%d", period)
    return result


def apply_ema(
    df: pd.DataFrame,
    period: int = 20,
) -> pd.DataFrame:
    """
    指数移動平均を計算し追加する。

    Args:
        df: OHLCデータ
        period: EMA期間

    Returns:
        EMAカラムが追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    col_name = f"ema_{period}"
    result[col_name] = ta.ema(result["close"], length=period)
    logger.debug("EMA計算完了: period=%d", period)
    return result


def apply_rsi(
    df: pd.DataFrame,
    period: int = 14,
) -> pd.DataFrame:
    """
    RSI（相対力指数）を計算し追加する。

    Args:
        df: OHLCデータ
        period: RSI期間

    Returns:
        RSIカラムが追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    result["rsi"] = ta.rsi(result["close"], length=period)
    logger.debug("RSI計算完了: period=%d", period)
    return result


def apply_macd(
    df: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """
    MACDを計算し追加する。

    macd, macd_histogram, macd_signal の3カラムを追加。

    Args:
        df: OHLCデータ
        fast: 短期EMA期間
        slow: 長期EMA期間
        signal: シグナル線期間

    Returns:
        MACDカラム群が追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    macd_result = ta.macd(result["close"], fast=fast, slow=slow, signal=signal)

    if macd_result is not None and not macd_result.empty:
        # pandas-taのカラム名を統一
        cols = macd_result.columns.tolist()
        rename_map: dict[str, str] = {}
        for c in cols:
            cl = c.lower()
            if "hist" in cl or "h_" in cl:
                rename_map[c] = "macd_histogram"
            elif "signal" in cl or "s_" in cl:
                rename_map[c] = "macd_signal"
            else:
                rename_map[c] = "macd"
        macd_result = macd_result.rename(columns=rename_map)
        result = pd.concat([result, macd_result], axis=1)

    logger.debug("MACD計算完了: fast=%d, slow=%d, signal=%d", fast, slow, signal)
    return result


def apply_bollinger_bands(
    df: pd.DataFrame,
    period: int = 20,
    std_dev: float = 2.0,
) -> pd.DataFrame:
    """
    ボリンジャーバンドを計算し追加する。

    bb_upper, bb_middle, bb_lower の3カラムを追加。

    Args:
        df: OHLCデータ
        period: 移動平均期間
        std_dev: 標準偏差の倍率

    Returns:
        ボリンジャーバンドカラム群が追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    bb = ta.bbands(result["close"], length=period, std=std_dev)

    if bb is not None and not bb.empty:
        cols = bb.columns.tolist()
        rename_map: dict[str, str] = {}
        for c in cols:
            cl = c.lower()
            if "bbl" in cl or "lower" in cl:
                rename_map[c] = "bb_lower"
            elif "bbm" in cl or "mid" in cl:
                rename_map[c] = "bb_middle"
            elif "bbu" in cl or "upper" in cl:
                rename_map[c] = "bb_upper"
            elif "bbb" in cl or "bandwidth" in cl:
                rename_map[c] = "bb_bandwidth"
            elif "bbp" in cl or "percent" in cl:
                rename_map[c] = "bb_percent"
        bb = bb.rename(columns=rename_map)
        # 主要3バンドのみ追加
        for col in ["bb_lower", "bb_middle", "bb_upper"]:
            if col in bb.columns:
                result[col] = bb[col]

    logger.debug("ボリンジャーバンド計算完了: period=%d, std=%.1f", period, std_dev)
    return result


def apply_atr(
    df: pd.DataFrame,
    period: int = 14,
) -> pd.DataFrame:
    """
    ATR（平均真のレンジ）を計算し追加する。

    Args:
        df: OHLCデータ
        period: ATR期間

    Returns:
        ATRカラムが追加されたDataFrame
    """
    _validate_ohlc(df)
    result = df.copy()
    result["atr"] = ta.atr(
        result["high"], result["low"], result["close"], length=period
    )
    logger.debug("ATR計算完了: period=%d", period)
    return result


def apply_vwap(df: pd.DataFrame) -> pd.DataFrame:
    """
    VWAP（出来高加重平均価格）を計算し追加する。

    volumeカラムが必要。日中データで最も有効。

    Args:
        df: OHLCVデータ

    Returns:
        VWAPカラムが追加されたDataFrame

    Raises:
        IndicatorError: volumeカラムが存在しない場合
    """
    _validate_ohlc(df)
    if "volume" not in df.columns:
        raise IndicatorError("VWAP計算にはvolumeカラムが必要です")

    result = df.copy()
    result["vwap"] = ta.vwap(
        result["high"], result["low"], result["close"], result["volume"]
    )
    logger.debug("VWAP計算完了")
    return result


# 指標名から計算関数へのディスパッチマップ
_INDICATOR_DISPATCH: dict[str, callable] = {
    IndicatorType.SMA: apply_sma,
    IndicatorType.EMA: apply_ema,
    IndicatorType.RSI: apply_rsi,
    IndicatorType.MACD: apply_macd,
    IndicatorType.BOLLINGER: apply_bollinger_bands,
    IndicatorType.ATR: apply_atr,
    IndicatorType.VWAP: apply_vwap,
}


def apply_indicators(
    df: pd.DataFrame,
    indicators: list[str],
    params: Optional[dict[str, dict]] = None,
) -> pd.DataFrame:
    """
    複数の指標を一括適用する。

    Args:
        df: OHLCデータ
        indicators: 適用する指標名のリスト（IndicatorType値）
        params: 指標ごとのパラメータ辞書（任意）
            例: {"sma": {"period": 50}, "rsi": {"period": 21}}

    Returns:
        全指標が追加されたDataFrame

    Raises:
        IndicatorError: 不明な指標名が含まれる場合
    """
    if params is None:
        params = {}

    result = df.copy()

    for indicator in indicators:
        func = _INDICATOR_DISPATCH.get(indicator)
        if func is None:
            raise IndicatorError(
                f"不明な指標: {indicator}。利用可能: {list(_INDICATOR_DISPATCH.keys())}"
            )

        indicator_params = params.get(indicator, {})
        try:
            result = func(result, **indicator_params)
        except TypeError as e:
            # パラメータ不正時のフォールバック
            logger.warning(
                "指標パラメータ不正: indicator=%s, params=%s, error=%s",
                indicator, indicator_params, str(e),
            )
            result = func(result)

    logger.info("指標一括適用完了: indicators=%s", indicators)
    return result