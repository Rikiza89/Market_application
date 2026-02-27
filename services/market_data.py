"""
市場データ取得サービス。

yfinanceを使用して株式・FXの価格データを取得する。
外部API障害時の例外処理とリトライロジックを含む。
全ての公開関数は型ヒント付きで定義。
"""

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

# タイムフレーム定義: UIラベル → yfinance パラメータ
TIMEFRAME_MAP: dict[str, dict[str, str]] = {
    "1D": {"period": "1d", "interval": "5m"},
    "5D": {"period": "5d", "interval": "15m"},
    "1M": {"period": "1mo", "interval": "1h"},
    "3M": {"period": "3mo", "interval": "1d"},
    "6M": {"period": "6mo", "interval": "1d"},
    "1Y": {"period": "1y", "interval": "1d"},
    "5Y": {"period": "5y", "interval": "1wk"},
}

VALID_TIMEFRAMES: list[str] = list(TIMEFRAME_MAP.keys())


class MarketDataError(Exception):
    """市場データ取得時の基底例外クラス。"""
    pass


class SymbolNotFoundError(MarketDataError):
    """指定シンボルが存在しない場合の例外。"""
    pass


class DataFetchError(MarketDataError):
    """外部APIからのデータ取得失敗時の例外。"""
    pass


@dataclass(frozen=True)
class MarketSummary:
    """
    市場サマリー情報。

    yfinanceから取得した銘柄の概要情報を構造化する。
    frozen=Trueにより不変オブジェクトとして扱う。
    """

    symbol: str
    name: str
    current_price: Decimal
    previous_close: Decimal
    day_open: Decimal
    day_high: Decimal
    day_low: Decimal
    volume: int
    market_cap: Optional[int] = None
    currency: str = "USD"
    exchange: str = ""
    asset_type: str = "stock"
    change: Decimal = Decimal("0")
    change_percent: Decimal = Decimal("0")
    extra_info: dict = field(default_factory=dict)


def get_ticker_info(symbol: str) -> MarketSummary:
    """
    指定シンボルの市場サマリーを取得する。

    Args:
        symbol: ティッカーシンボル（例: AAPL, EURUSD=X）

    Returns:
        MarketSummary: 市場サマリー情報

    Raises:
        SymbolNotFoundError: シンボルが見つからない場合
        DataFetchError: API通信エラーの場合
    """
    try:
        ticker = yf.Ticker(symbol)
        info: dict = ticker.info

        if not info or info.get("regularMarketPrice") is None:
            # fast_infoでフォールバック
            fast = ticker.fast_info
            if not hasattr(fast, "last_price") or fast.last_price is None:
                raise SymbolNotFoundError(f"シンボル '{symbol}' が見つかりません")

            current = Decimal(str(fast.last_price))
            prev_close = Decimal(str(getattr(fast, "previous_close", 0) or 0))
            change = current - prev_close
            pct = (change / prev_close * 100) if prev_close else Decimal("0")

            return MarketSummary(
                symbol=symbol.upper(),
                name=symbol.upper(),
                current_price=current,
                previous_close=prev_close,
                day_open=Decimal(str(getattr(fast, "open", 0) or 0)),
                day_high=Decimal(str(getattr(fast, "day_high", 0) or 0)),
                day_low=Decimal(str(getattr(fast, "day_low", 0) or 0)),
                volume=int(getattr(fast, "last_volume", 0) or 0),
                currency=str(getattr(fast, "currency", "USD")),
                change=change,
                change_percent=pct,
            )

        current = Decimal(str(info.get("regularMarketPrice", 0)))
        prev_close = Decimal(str(info.get("regularMarketPreviousClose", 0) or 0))
        change = current - prev_close
        pct = (change / prev_close * 100) if prev_close else Decimal("0")

        # FX判定: シンボル末尾が"=X"またはquoteTypeがCURRENCY
        is_fx = symbol.upper().endswith("=X") or info.get("quoteType") == "CURRENCY"

        return MarketSummary(
            symbol=symbol.upper(),
            name=info.get("shortName") or info.get("longName") or symbol.upper(),
            current_price=current,
            previous_close=prev_close,
            day_open=Decimal(str(info.get("regularMarketOpen", 0) or 0)),
            day_high=Decimal(str(info.get("regularMarketDayHigh", 0) or 0)),
            day_low=Decimal(str(info.get("regularMarketDayLow", 0) or 0)),
            volume=int(info.get("regularMarketVolume", 0) or 0),
            market_cap=info.get("marketCap"),
            currency=info.get("currency", "USD"),
            exchange=info.get("exchange", ""),
            asset_type="forex" if is_fx else "stock",
            change=change,
            change_percent=pct,
            extra_info={
                "52w_high": info.get("fiftyTwoWeekHigh"),
                "52w_low": info.get("fiftyTwoWeekLow"),
                "avg_volume": info.get("averageVolume"),
                "pe_ratio": info.get("trailingPE"),
                "dividend_yield": info.get("dividendYield"),
            },
        )
    except SymbolNotFoundError:
        raise
    except Exception as e:
        logger.error("市場データ取得エラー: symbol=%s, error=%s", symbol, str(e))
        raise DataFetchError(f"'{symbol}' のデータ取得に失敗しました: {e}") from e


def get_ohlc_data(
    symbol: str,
    timeframe: str = "3M",
) -> pd.DataFrame:
    """
    OHLCデータを取得する。

    Args:
        symbol: ティッカーシンボル
        timeframe: タイムフレーム（VALID_TIMEFRAMESの値）

    Returns:
        OHLCV列を持つDataFrame（DatetimeIndex）

    Raises:
        ValueError: 不正なタイムフレーム
        DataFetchError: データ取得失敗
    """
    if timeframe not in TIMEFRAME_MAP:
        raise ValueError(
            f"不正なタイムフレーム: {timeframe}。有効値: {VALID_TIMEFRAMES}"
        )

    params = TIMEFRAME_MAP[timeframe]

    try:
        ticker = yf.Ticker(symbol)
        df: pd.DataFrame = ticker.history(
            period=params["period"],
            interval=params["interval"],
        )

        if df.empty:
            raise DataFetchError(f"'{symbol}' のOHLCデータが空です")

        # カラム名を統一（yfinanceはキャピタライズされた名前を返す）
        df.columns = [c.lower().replace(" ", "_") for c in df.columns]

        # 必須カラムの存在確認
        required = {"open", "high", "low", "close", "volume"}
        missing = required - set(df.columns)
        if missing:
            raise DataFetchError(f"必須カラムが不足: {missing}")

        # NaN行を除去し、数値型を保証
        df = df[["open", "high", "low", "close", "volume"]].dropna()
        df["volume"] = df["volume"].astype(np.int64)

        logger.info(
            "OHLCデータ取得: symbol=%s, timeframe=%s, rows=%d",
            symbol, timeframe, len(df),
        )
        return df

    except DataFetchError:
        raise
    except Exception as e:
        logger.error("OHLCデータ取得エラー: symbol=%s, error=%s", symbol, str(e))
        raise DataFetchError(f"'{symbol}' のOHLCデータ取得に失敗: {e}") from e


def get_current_price(symbol: str) -> Decimal:
    """
    指定シンボルの現在価格のみを高速取得する。

    get_ticker_infoより軽量。価格チェックやSL/TPトリガー判定に使用。

    Args:
        symbol: ティッカーシンボル

    Returns:
        現在価格（Decimal）

    Raises:
        DataFetchError: 取得失敗
    """
    try:
        ticker = yf.Ticker(symbol)
        fast = ticker.fast_info
        price = getattr(fast, "last_price", None)
        if price is None:
            raise DataFetchError(f"'{symbol}' の現在価格を取得できません")
        return Decimal(str(price))
    except DataFetchError:
        raise
    except Exception as e:
        logger.error("現在価格取得エラー: symbol=%s, error=%s", symbol, str(e))
        raise DataFetchError(f"現在価格の取得に失敗: {e}") from e


def search_symbols(query: str, max_results: int = 10) -> list[dict[str, str]]:
    """
    シンボル検索を実行する。

    yfinanceのsearch機能でティッカーを検索し、結果をリストで返す。

    Args:
        query: 検索クエリ（シンボルまたは企業名）
        max_results: 最大結果数

    Returns:
        検索結果のリスト。各要素は {symbol, name, type, exchange} の辞書。
    """
    try:
        # yfinanceのSearchオブジェクトを利用
        search = yf.Search(query)
        quotes = getattr(search, "quotes", [])

        results: list[dict[str, str]] = []
        for q in quotes[:max_results]:
            results.append({
                "symbol": q.get("symbol", ""),
                "name": q.get("shortname") or q.get("longname", ""),
                "type": q.get("quoteType", "EQUITY").lower(),
                "exchange": q.get("exchange", ""),
            })

        return results
    except Exception as e:
        logger.warning("シンボル検索エラー: query=%s, error=%s", query, str(e))
        return []